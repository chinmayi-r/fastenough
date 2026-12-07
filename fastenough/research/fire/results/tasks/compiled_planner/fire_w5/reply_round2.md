The recorded games and last round's validation show three things:
- **Bank once.** The planner fetches threatened, far-side items first, then sweeps the rest and banks once. The previous program already does this; it beat the reflex in all 10 rooms (0.79 against 0.63).
- **Deaths came only after banking.** All 4 deaths happened when an empty bag gambled through fire, followed by a blind `home True`. Dying with an empty bag costs nothing banked, so gambling is right. But it chose the item by value alone and ignored how much fire lay on the way there and back.
- **Small leaks.** It went straight home through fire with a loaded bag even when a fire-free item lay 0 or 1 cells away. Room 103 shows the planner picking such an item first. It also stopped for good when nothing fire-free was left.

What this program does differently:
1. **Fire-aware routes.** A Dijkstra over the predicted fire counts the burning cells stepped on, cell by cell at the time of arrival. This gives a health cost for a fire route out and back.
2. **Choosing a gamble.** An empty-bag gamble picks the item with the best value × chance. The chance comes from health margin against that cost, and from finishing before the episode ends.
3. **Loaded bag, no fire-free home.** It grabs an item within reach first if health allows, then goes home by the route with the fewest fire cells.
4. **Planner unchanged otherwise.** It falls back to waiting instead of stopping while items remain, and it never crashes.

```python
"""Trip planner for the fire task (api v1, runs under v2/v3), round 2.

Each decision: predict when every cell burns (front speed estimated from the fire seen so far), predict when
half the floor burns, then search orders of items with up to three bankings. A trip's bag counts only with the
chance that its walk home stays clear of fire and ends before the episode does. Execute the first step, replan.
New: fire-crossing decisions use a predicted-fire Dijkstra that counts burning cells stepped on (health cost),
for an empty-bag gamble out and back, and for a loaded bag whose fire-free way home closed.
"""
import math
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _bfs(starts, passable):
    dist = {}
    dq = deque()
    for s in starts:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        x, y = c
        for dx, dy in N4:
            n = (x + dx, y + dy)
            if n in passable and n not in dist:
                dist[n] = d
                dq.append(n)
    return dist


def _sig(z):
    if z != z:
        return 0.0
    if z > 30:
        return 1.0
    if z < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.origin = None
        self.hist = []
        self.fails = {}
        self.skip_fire = set()
        self.prior = 12.0

    # ------------------------------------------------------------------ helpers
    def _home_cmd(self, obs):
        h = obs.get("home") or {}
        if h.get("ticks") is not None:
            return ("home",)
        return ("home", True)

    def _fallback(self, obs):
        if obs.get("bag"):
            return self._home_cmd(obs)
        return self._empty_fallback(obs)

    def _empty_fallback(self, obs):
        items = [i for i in (obs.get("items") or [])
                 if i.get("where") == "floor" and i.get("kind", "item") != "person" and (i.get("value") or 0) > 0]
        reach = [i for i in items if i.get("ticks_to_get") is not None and self.fails.get(i["id"], 0) < 2]
        if reach:
            b = max(reach, key=lambda i: (i["value"] / (i["ticks_to_get"] + 1.0), -i["id"]))
            return ("get", b["id"])
        if (obs.get("health") or 0) > 10:
            far = [i for i in items if i["id"] not in self.skip_fire and i["value"] > 0.3]
            if far:
                b = max(far, key=lambda i: (i["value"], -i["id"]))
                return ("get", b["id"], True)
        return None

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                return None

    # ------------------------------------------------------------------ fire-crossing routes
    def _burn_dij(self, src, t0, C, goal_row=None):
        """Lexicographic (burning cells stepped on, steps). Returns dict, or (burns, steps) of first goal."""
        firedom, isburn, tpc = C["firedom"], C["isburn"], C["tpc"]
        best = {src: (0, 0)}
        hp = [(0, 0, src)]
        while hp:
            b, s, c = heapq.heappop(hp)
            if best.get(c, (INF, INF)) < (b, s):
                continue
            if goal_row is not None and c[1] >= goal_row:
                return (b, s)
            x, y = c
            for dx, dy in N4:
                n = (x + dx, y + dy)
                if n not in firedom:
                    continue
                ns = s + 1
                nb = b + (1 if isburn(n, t0 + ns * tpc) else 0)
                if (nb, ns) < best.get(n, (INF, INF)):
                    best[n] = (nb, ns)
                    heapq.heappush(hp, (nb, ns, n))
        if goal_row is not None:
            return None
        return best

    def _gamble(self, obs, C):
        health = obs.get("health") or 0
        tick = C["tick"]
        tpc, pick, drop, hl, loss = C["tpc"], C["pick"], C["drop"], C["hloss"], C["loss"]
        rpos = C["rpos"]
        items = [i for i in (obs.get("items") or [])
                 if i.get("where") == "floor" and i.get("kind", "item") != "person"
                 and (i.get("value") or 0) > 0.3 and i["id"] not in self.skip_fire
                 and self.fails.get(i["id"], 0) < 3]
        if not items or health <= 2:
            return None
        D = self._burn_dij(rpos, tick, C)
        end = min(C["dl"], C["cap"])
        best = None
        for it in items:
            cx, cy = it["cell"]
            rc = [(cx + dx, cy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                  if (cx + dx, cy + dy) in C["firedom"]]
            opts = [(D[c], c) for c in rc if c in D]
            if not opts:
                continue
            (b1, s1), c = min(opts)
            ta = tick + s1 * tpc
            pb = 1 if C["isburn"](c, ta + pick) else 0
            H = self._burn_dij(c, ta + pick, C, goal_row=C["safe_from"])
            if H is None:
                continue
            b2, s2 = H
            cost = (b1 + b2) * tpc * hl + pb * pick * hl
            tend = ta + pick + s2 * tpc + drop
            margin = health - cost
            p = _sig((margin - 6.0) / (8.0 + 0.25 * cost))
            if end != INF:
                p *= _sig((end - tend) / 15.0)
            if tend >= C["cap"]:
                p = 0.0
            v = it["value"]
            if it.get("burning"):
                v -= loss * (it.get("start") or v) * max(0, ta + pick - tick)
            v = max(0.0, v)
            sc = v * p
            if best is None or sc > best[0]:
                best = (sc, it)
        if best is None or best[0] <= 0.03:
            return None
        it = best[1]
        if it.get("ticks_to_get") is not None and self.fails.get(it["id"], 0) < 2:
            return ("get", it["id"])
        return ("get", it["id"], True)

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        bag = list(obs.get("bag") or [])
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and res is not None and not res.get("done"):
            if last[0] == "home" and len(last) > 1 and last[1] is True:
                return None
            if last[0] == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(k)
                else:
                    self.fails[k] = self.fails.get(k, 0) + 1

        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick = costs.get("pick_ticks", 10)
        drop = costs.get("drop_ticks", 5)
        loss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        people = obs.get("people")
        if bag and people and people.get("with_robot"):
            return self._home_cmd(obs)

        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open") or [])
        burning = set(tuple(c) for c in g.get("burning") or [])
        blocked = set()
        gl = obs.get("glass")
        if gl and gl.get("cells"):
            blocked = set(tuple(c) for c in gl["cells"])
        firedom = opn | burning
        free = opn - burning - blocked
        safe_from = g.get("safe_rows_from", 11)
        rpos = tuple(obs["robot"]["cell"])

        # ---- fire front speed (ticks per cell)
        if burning and self.origin is None:
            self.origin = set(burning)
        rate = self.prior
        if self.origin and tick > 0:
            od = _bfs(self.origin, firedom)
            maxd = max([od.get(c, 0) for c in burning] or [0])
            rate = (self.prior * 2.0 + tick) / (2.0 + maxd)
        rate = min(30.0, max(5.0, rate))
        Fd = _bfs(burning, firedom) if burning else {}

        def farr(c):
            d = Fd.get(c)
            return INF if d is None else tick + d * rate

        # ---- when does the episode end (half the floor burning)
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.rules.get("end_share", 0.5)) or 0.5
        self.hist.append((tick, share))
        slope = 0.0
        past = [h for h in self.hist if h[0] <= tick - 40]
        if past:
            t0, s0 = past[-1]
            if tick > t0:
                slope = (share - s0) / float(tick - t0)
        if tick > 0:
            slope = max(slope, 2.0 * share / tick)
        dl = tick + (end_share - share) / slope if slope > 1e-6 else INF
        tl = obs.get("ticks_left")
        cap = tick + (tl if tl is not None else max(0, 500 - tick))

        def isburn(c, t):
            return c in burning or farr(c) <= t

        C = {"firedom": firedom, "isburn": isburn, "tpc": tpc, "pick": pick, "drop": drop,
             "hloss": hloss, "loss": loss, "tick": tick, "rpos": rpos, "dl": dl, "cap": cap,
             "safe_from": safe_from}

        items = obs.get("items") or []
        health = obs.get("health") or 0

        # ---- loaded bag, no fire-free way home: grab what is in reach if cheap, then home through fire
        home_obs = obs.get("home") or {}
        if bag and home_obs.get("ticks") is None:
            H = self._burn_dij(rpos, tick, C, goal_row=safe_from)
            hc = (H[0] * tpc * hloss) if H else 0.0
            in_fire = bool((obs.get("robot") or {}).get("in_fire"))
            if not in_fire and H is not None:
                near = [i for i in items if i.get("where") == "floor" and i.get("kind", "item") != "person"
                        and (i.get("value") or 0) > 0.3 and i.get("ticks_to_get") is not None
                        and i["ticks_to_get"] <= pick + tpc and self.fails.get(i["id"], 0) < 1]
                if near:
                    b = max(near, key=lambda i: (i["value"], -i["id"]))
                    H2 = self._burn_dij(rpos, tick + b["ticks_to_get"], C, goal_row=safe_from)
                    hc2 = (H2[0] * tpc * hloss) if H2 else INF
                    tend = tick + b["ticks_to_get"] + (H2[1] * tpc if H2 else 0) + drop
                    if health - hc2 > 30 and tend < min(dl, cap) - 10:
                        return ("get", b["id"])
            return ("home", True)

        # ---- people: fetch a person first when the bag is empty and they are worth it
        if not bag and people:
            ps = [i for i in items if i.get("kind") == "person" and i.get("where") == "floor"
                  and i.get("ticks_to_get") is not None and (i.get("value") or 0) > 0
                  and self.fails.get(i["id"], 0) < 2]
            others = [i.get("value") or 0 for i in items
                      if i.get("where") == "floor" and i.get("kind", "item") != "person"]
            if ps:
                p = max(ps, key=lambda i: i["value"])
                if p["value"] >= max(others or [0]):
                    return ("get", p["id"])

        def pr(slack, dt):
            if slack == INF:
                return 1.0
            return _sig((slack - 2.0) / (4.0 + 0.1 * max(0.0, dt)))

        def prd(slack, dt):
            if slack == INF:
                return 1.0
            return _sig((slack - 3.0) / (6.0 + 0.15 * max(0.0, dt)))

        # ---- routes home
        safe_cells = [c for c in free if c[1] >= safe_from]
        Hd = _bfs(safe_cells, free)
        hcache = {}

        def home_info(x):
            if x in hcache:
                return hcache[x]
            cur, s, minoff = x, 0, INF
            out = None
            while True:
                if cur[1] >= safe_from:
                    out = (s, minoff, cur)
                    break
                best_n = None
                for dx, dy in N4:
                    n = (cur[0] + dx, cur[1] + dy)
                    if n in Hd:
                        key = (Hd[n], -Fd.get(n, 999))
                        if best_n is None or key < best_n[0]:
                            best_n = (key, n)
                if best_n is None:
                    break
                n = best_n[1]
                if cur in Hd and Hd[n] >= Hd[cur]:
                    break
                cur = n
                s += 1
                d = Fd.get(cur)
                if d is not None:
                    minoff = min(minoff, d * rate - tpc * s)
                if s > 400:
                    break
            hcache[x] = out
            return out

        # ---- candidates
        D0 = _bfs([rpos], free)
        cands, reach, rep, rwalk = [], [], [], []
        for it in items:
            if it.get("where") != "floor" or it.get("kind", "item") == "person":
                continue
            if (it.get("value") or 0) <= 0.05 or self.fails.get(it["id"], 0) >= 2:
                continue
            if it.get("ticks_to_get") is None:
                continue
            cx, cy = it["cell"]
            rc = [(cx + dx, cy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (cx + dx, cy + dy) in free]
            if not rc:
                continue
            cands.append(it)
            reach.append(rc)
            rep.append(min(rc, key=lambda c: (D0.get(c, 10 ** 6), c)))
            rwalk.append(max(0, it["ticks_to_get"] - pick))
        nC = len(cands)

        dmat = []
        for a in range(nC):
            Da = _bfs([rep[a]], free)
            row = []
            for b in range(nC):
                ds = [Da[c] for c in reach[b] if c in Da]
                row.append(min(ds) if ds else None)
            dmat.append(row)
        hdist = {}

        def dist_from(src, b):
            if src[0] == "i":
                return dmat[src[1]][b]
            e = src[1]
            if e not in hdist:
                De = _bfs([e], free)
                row = []
                for bb in range(nC):
                    ds = [De[c] for c in reach[bb] if c in De]
                    row.append(min(ds) if ds else None)
                hdist[e] = row
            return hdist[e][b]

        def vpick(b, tp):
            it = cands[b]
            v = it["value"]
            lp = loss * (it.get("start") or v)
            if it.get("burning"):
                v -= lp * max(0, tp - tick)
            else:
                d = Fd.get(tuple(it["cell"]))
                if d is not None:
                    v -= lp * max(0.0, tp - (tick + d * rate))
            return max(0.0, v)

        def pos_of(src):
            if src[0] == "r":
                return rpos
            if src[0] == "i":
                return rep[src[1]]
            return src[1]

        upv = [c["value"] for c in cands]
        best = {"v": -1.0, "a": None}
        budget = [25000]
        eps = 1e-4

        def rec(src, T, bagv, bagn, cum, banked, mask, trips, first):
            budget[0] -= 1
            if bagn == 0:
                v = banked - eps * (T - tick)
                if v > best["v"]:
                    best["v"] = v
                    best["a"] = first
            if budget[0] <= 0:
                return
            rem = 0.0
            for b in range(nC):
                if mask >> b & 1:
                    rem += upv[b]
            if banked + cum * (bagv + rem) <= best["v"]:
                return
            kids = []
            if trips < 3:
                for b in range(nC):
                    if not (mask >> b & 1):
                        continue
                    if src[0] == "r":
                        w = rwalk[b]
                    else:
                        dc = dist_from(src, b)
                        if dc is None:
                            continue
                        w = tpc * dc
                    Ta = T + w
                    Tp = Ta + pick
                    if Tp >= cap:
                        continue
                    q = pr(farr(rep[b]) - Ta, Ta - tick)
                    v = vpick(b, Tp) * q
                    if v <= 0.01:
                        continue
                    kids.append((v / (w + pick), b, Tp, v))
                kids.sort(key=lambda k: (-k[0], k[1]))
            for _, b, Tp, v in kids:
                rec(("i", b), Tp, bagv + v, bagn + 1, cum, banked, mask & ~(1 << b), trips,
                    first if first is not None else ("get", cands[b]["id"]))
                if budget[0] <= 0:
                    return
            if bagn > 0:
                info = home_info(pos_of(src))
                if info is None:
                    return
                steps, off, e2 = info
                Tb = T + tpc * steps + drop
                if Tb >= cap:
                    return
                slack = INF if off == INF else tick + off - T
                p = pr(slack, T - tick) * prd(dl - Tb, T - tick)
                if p <= 0.0:
                    return
                rec(("h", e2), Tb, 0.0, 0, cum * p, banked + cum * p * bagv, mask, trips + 1,
                    first if first is not None else ("home",))

        init_bag = obs.get("bag_value") or 0.0
        rec(("r",), tick, float(init_bag), len(bag), 1.0, 0.0, (1 << nC) - 1, 0, None)

        act = best["a"]
        if act is not None and act[0] == "get":
            return act
        if bag:
            return self._home_cmd(obs)
        # empty bag, the fire-free plan has nothing worth doing: gamble (costs nothing banked)
        g2 = self._gamble(obs, C)
        if g2 is not None:
            return g2
        left = [i for i in items if i.get("where") == "floor" and (i.get("value") or 0) > 0.3]
        if left and tick < cap - 10:
            return ("wait", 10)
        return None
```