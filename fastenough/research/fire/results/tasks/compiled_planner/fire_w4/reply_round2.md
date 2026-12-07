The recorded games show four things:

- **Multi-pick chains work.** The best rooms (107, 108, 101) fetch many items in one bag, take the far ones that burn soonest first, and bank once.
- **The previous program planned against one fire forecast.** When the fire ran faster than that forecast (room 118: 0.32 against the reflex's 0.68), its chain left high-value items to burn.
- **Most deaths came from through-fire trips with an empty bag** (rooms 110, 111, 115). They cost nothing already banked, so they stay as a last resort, but now need a larger health margin.

What changes:

- **Three imagined futures.** The new program plans the pick order under a normal, a fast and a very fast fire. Each future also has its own estimate of when half the floor burns.
- **Choosing the first command.** Each candidate first command is scored by its weighted mean final value across the three futures, like the planner does. A command that loses the bag in a future scores 0 there, so risky chains are dropped when the fire is fast.
- **Unchanged parts.** Fire-free banking, retrying a failed get only through fire, the guard against repeating a failed command, and a crash-proof fallback are kept.

```python
import heapq
from collections import deque

D4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
BIG = 10 ** 9


def bfs(sources, passable):
    dist = {}
    q = deque()
    for s in sources:
        if s in passable and s not in dist:
            dist[s] = 0
            q.append(s)
    while q:
        c = q.popleft()
        d = dist[c] + 1
        for dx, dy in D4:
            n = (c[0] + dx, c[1] + dy)
            if n in passable and n not in dist:
                dist[n] = d
                q.append(n)
    return dist


# (fire speed factor on ticks-per-cell, end-rate factor, weight)
SCENARIOS = ((1.0, 1.0, 0.4), (0.72, 1.3, 0.4), (0.52, 1.7, 0.2))


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.origin = None
        self.t_origin = 0
        self.hist = []
        self.fail_get = set()
        self.fail_fire = set()

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            self._record(obs)
        except Exception:
            pass
        try:
            cmd = self._decide(obs)
        except Exception:
            cmd = self._fallback(obs)
        return self._guard(obs, cmd)

    def _record(self, obs):
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is None or res is None or res.get("done"):
            return
        if last[0] == "get" and len(last) >= 2:
            if len(last) >= 3 and last[2] is True:
                self.fail_fire.add(last[1])
            else:
                self.fail_get.add(last[1])

    def _guard(self, obs, cmd):
        try:
            last, res = obs.get("last_command"), obs.get("last_result")
            if cmd is None or last is None or res is None or res.get("done"):
                return cmd
            if list(cmd) == list(last):
                if cmd[0] == "home" and len(cmd) == 1 and obs.get("bag"):
                    return ("home", True)
                return None
            return cmd
        except Exception:
            return cmd

    def _fallback(self, obs):
        try:
            if obs["bag"]:
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            todo = [i for i in obs["items"]
                    if i["where"] == "floor" and i["value"] > 0
                    and i.get("ticks_to_get") is not None and i["id"] not in self.fail_get]
            if not todo:
                return None
            best = max(todo, key=lambda i: i["value"] / (i["ticks_to_get"] + 10.0))
            return ("get", best["id"])
        except Exception:
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs["tick"]
        costs = obs.get("costs") or {}
        walk = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        loss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        g = obs["grid"]
        nx, ny = g["nx"], g["ny"]
        walls = set(tuple(c) for c in g["walls"])
        burning = set(tuple(c) for c in g["burning"])
        open_ = set(tuple(c) for c in g["open"])
        safe_from = g["safe_rows_from"]
        free = open_ - burning
        nonwall = set((i, j) for i in range(nx) for j in range(ny)) - walls
        robot = tuple(obs["robot"]["cell"])
        bag = obs["bag"]
        bag_value = float(obs.get("bag_value") or 0.0)
        health = obs.get("health", 100)
        total = float(obs.get("total_value") or 1.0) or 1.0
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        # ---- fire speed estimate (ticks per cell of the front)
        if burning and self.origin is None:
            self.origin = set(burning)
            self.t_origin = tick
        fire_dist = bfs(burning, nonwall) if burning else {}
        if self.origin:
            od = bfs(self.origin, nonwall)
            R = max([od.get(c, 0) for c in burning] or [0])
            tpc = (tick - self.t_origin + 30.0) / (R + 2.0)
        else:
            tpc = 15.0
        tpc = min(40.0, max(5.0, tpc))

        # ---- burning-share rate
        share = float(obs.get("burning_share") or 0.0)
        end = float(obs.get("end_share") or 0.5)
        self.hist.append((tick, share))
        avg = share / tick if tick > 0 else 0.0
        recent = 0.0
        for (t0, s0) in reversed(self.hist):
            if tick - t0 >= 40:
                recent = (share - s0) / float(tick - t0)
                break
        base_rate = max(avg, recent)
        t_cap = tick + obs.get("ticks_left", 500)

        # ---- loaded bag, no fire-free way home: go now
        if bag and home_ticks is None:
            return ("home", True)

        safe_cells = [c for c in free if c[1] >= safe_from]
        dist_home = bfs(safe_cells, free)

        # ---- candidates (scenario independent part)
        cands = []
        for it in obs["items"]:
            if it.get("where") != "floor" or it.get("value", 0) <= 0.01:
                continue
            if it["id"] in self.fail_get or it.get("ticks_to_get") is None:
                continue
            if it.get("kind", "item") == "person":
                continue
            c = tuple(it["cell"])
            reach = [(c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            reach = [x for x in reach if x in dist_home]
            if not reach:
                continue
            p = c if c in reach else min(reach, key=lambda x: dist_home[x])
            cands.append({
                "id": it["id"], "cell": c, "reach": reach, "p": p,
                "hd": dist_home[p], "tget": it["ticks_to_get"],
                "v0": float(it["value"]), "s": float(it.get("start", it["value"])),
                "burn": bool(it.get("burning")), "fd": fire_dist.get(c),
            })
        N = len(cands)
        trav = [[None] * N for _ in range(N)]
        for a in range(N):
            da = bfs([cands[a]["p"]], free)
            for b in range(N):
                if a == b:
                    continue
                ds = [da[r] for r in cands[b]["reach"] if r in da]
                trav[a][b] = walk * min(ds) if ds else None
        for b in range(N):
            ds = [dist_home[r] for r in cands[b]["reach"] if r in dist_home]
            cands[b]["fromhome"] = walk * min(ds) if ds else None

        def home_time(pos):
            if pos == -1:
                return home_ticks if home_ticks is not None else 0
            if pos >= 0:
                return walk * cands[pos]["hd"] + drop_t
            return 0

        # ---- plan under one imagined future; best (value, finish) per first command
        def plan(fct, rf):
            tps = tpc * fct
            rate = base_rate * rf
            t_share = tick + max(0.0, end - share - 0.01) / rate if rate > 1e-6 else BIG
            T_end = min(t_cap, t_share) - 3

            def ign(c):
                d = fire_dist.get(c)
                return BIG if d is None else tick + tps * d

            L = {}
            heap = []
            for c in safe_cells:
                v = min(ign(c), T_end) - drop_t
                L[c] = v
                heap.append((-v, c))
            heapq.heapify(heap)
            done = set()
            while heap:
                nv, c = heapq.heappop(heap)
                if c in done:
                    continue
                done.add(c)
                v = -nv
                for dx, dy in D4:
                    n = (c[0] + dx, c[1] + dy)
                    if n in free and n not in done:
                        cand = min(ign(n), v - walk)
                        if cand > L.get(n, -BIG):
                            L[n] = cand
                            heapq.heappush(heap, (-cand, n))

            Lc = []
            igc = []
            for cb in cands:
                vals = [L[x] for x in cb["reach"] if x in L]
                Lc.append(max(vals) if vals else -BIG)
                igc.append(BIG if cb["fd"] is None else tick + tps * cb["fd"])

            def vat(b, t):
                cb = cands[b]
                if cb["burn"]:
                    v = cb["v0"] - loss * cb["s"] * (t - tick)
                elif igc[b] < BIG / 2:
                    v = cb["v0"] - loss * cb["s"] * max(0.0, t - igc[b])
                else:
                    v = cb["v0"]
                return max(0.0, v)

            res = {}

            def note(s):
                fin = s[2] + (home_time(s[1]) if s[3] > 0 else 0)
                if s[3] > 0 and fin > T_end:
                    val = s[4]
                else:
                    val = s[3] + s[4]
                first = s[5]
                if first is None:
                    first = ("home",) if bag_value > 0 else None
                old = res.get(first)
                if old is None or (val, -fin) > (old[0], -old[1]):
                    res[first] = (val, fin)

            start = (0, -1, float(tick), bag_value, 0.0, None)
            note(start)
            frontier = [start]
            for _ in range(2 * N + 1):
                nxt = {}

                def put(ns):
                    key = (ns[0], ns[1], ns[3] > 0, ns[5])
                    old = nxt.get(key)
                    if old is None or (ns[3] + ns[4], -ns[2]) > (old[3] + old[4], -old[2]):
                        nxt[key] = ns

                for (mask, pos, t, bg, bk, first) in frontier:
                    if bg > 0 and pos != -2:
                        if not (pos == -1 and home_ticks is None):
                            put((mask, -2, t + home_time(pos), 0.0, bk + bg, first or ("home",)))
                    for b in range(N):
                        if (mask >> b) & 1:
                            continue
                        cb = cands[b]
                        if pos == -1:
                            tr = cb["tget"] - pick_t
                        elif pos == -2:
                            tr = cb["fromhome"]
                        else:
                            tr = trav[pos][b]
                        if tr is None:
                            continue
                        tp = t + max(0, tr) + pick_t
                        v = vat(b, tp)
                        if v <= 0.05:
                            continue
                        nb = bg + v
                        margin = 5.0 + 15.0 * nb / total
                        if tp + margin > Lc[b]:
                            continue
                        put((mask | (1 << b), b, tp, nb, bk, first or ("get", cb["id"])))
                if not nxt:
                    break
                frontier = sorted(nxt.values(), key=lambda s: (-(s[3] + s[4]), s[2]))[:250]
                for s in frontier:
                    note(s)
            return res

        results = []
        for fct, rf, w in SCENARIOS:
            try:
                results.append((w, plan(fct, rf)))
            except Exception:
                pass
        keys = set()
        for w, r in results:
            keys.update(r.keys())
        best_cmd, best_key = None, None
        for k in keys:
            sc = 0.0
            fs = 0.0
            ws = 0.0
            for w, r in results:
                if k in r:
                    sc += w * r[k][0]
                    fs += w * r[k][1]
                    ws += w
            fin = fs / ws if ws > 0 else BIG
            key = (round(sc, 3), -fin)
            if best_key is None or key > best_key:
                best_key, best_cmd = key, k

        if best_cmd is not None and best_key[0] > 0.0:
            if best_cmd[0] == "home" and not bag:
                best_cmd = None
            if best_cmd is not None:
                return best_cmd
        if bag:
            return ("home",) if home_ticks is not None else ("home", True)

        # ---- empty bag: any fire-free fetch is a free option
        todo = [i for i in obs["items"]
                if i.get("where") == "floor" and i.get("value", 0) > 0.05
                and i.get("kind", "item") != "person"
                and i.get("ticks_to_get") is not None and i["id"] not in self.fail_get]
        if todo:
            b = max(todo, key=lambda i: i["value"] / (i["ticks_to_get"] + 10.0))
            return ("get", b["id"])

        # ---- empty bag, only through fire (nothing banked is at risk)
        rate = base_rate * 1.3
        t_share = tick + max(0.0, end - share - 0.01) / rate if rate > 1e-6 else BIG
        T_end = min(t_cap, t_share) - 3

        def fire_map(sources):
            dist = {}
            hp = []
            for s in sources:
                if s not in dist:
                    dist[s] = 0
                    hp.append((0, s))
            heapq.heapify(hp)
            while hp:
                d, c = heapq.heappop(hp)
                if d > dist.get(c, BIG):
                    continue
                for dx, dy in D4:
                    n = (c[0] + dx, c[1] + dy)
                    if n in open_:
                        nd = d + 1 + (1000 if n in burning else 0)
                        if nd < dist.get(n, BIG):
                            dist[n] = nd
                            heapq.heappush(hp, (nd, n))
            return dist

        fr = fire_map([robot])
        fh = fire_map([c for c in open_ if c[1] >= safe_from])
        options = []
        for it in obs["items"]:
            if it.get("where") != "floor" or it.get("value", 0) <= 0.05:
                continue
            if it["id"] in self.fail_fire or it.get("kind", "item") == "person":
                continue
            c = tuple(it["cell"])
            bestc = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (c[0] + dx, c[1] + dy)
                    if r in fr and r in fh:
                        tot = fr[r] + fh[r]
                        if bestc is None or tot < bestc:
                            bestc = tot
            if bestc is None:
                continue
            fires, steps = bestc // 1000, bestc % 1000
            need = fires * walk * hloss
            if health > 2.0 * need + 20 and tick + steps * walk + pick_t + drop_t + 20 < T_end:
                options.append((it["value"] / (1.0 + need / 40.0), -need, it["id"]))
        if options:
            options.sort(reverse=True)
            return ("get", options[0][2], True)
        return None
```