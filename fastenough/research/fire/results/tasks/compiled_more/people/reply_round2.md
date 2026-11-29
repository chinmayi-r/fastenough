The previous program beat the reflex by 0.20, but three problems show in the records:

1. **It almost never fetched the person** (worth 12 of about 42). Its fire forecast before tick 25 assumed 12 ticks per cell of spread, which is about twice what the slow agent's games show. So every slow walk home with the person looked unsafe. The reflex took the person in rooms 110 and 111 and beat it there.
2. **The slow agent's games give the real walking pace with a person.** Each "home" carrying a person took about twice its estimate, roughly 15 to 17 ticks per cell. The program keeps and learns that figure.
3. **It finished most rooms with 100 to 300 ticks of "wait 10"** while items were still on the floor behind fire. Its banked value was safe and its health was often 100.

What this program does differently:

- **Fire forecast:** it starts from a calmer prior (20 ticks per cell). It blends in the observed growth as the burning count rises, and still assumes the fastest arm of the fire runs ahead of the average.
- **Two plans per option:** each first move is played out with two follow-on rules, "best value per tick" and "fetch the person as soon as the bag is empty". It keeps the better result, so trips that end with the person are not undervalued.
- **A fallback when nothing is safe:** with an empty bag, a failed trip can only lose the item being fetched, never what is banked. So instead of waiting, it estimates the fire cells on the way there and back and the health they cost. It then fetches the best item it can survive, crossing fire if it must, and banks through fire if it must.

The rest (rollout planner, forecast of the 50 % end, fire-free routes when they exist) is kept.

```python
import math
import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        costs = rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4)
        self.pick = costs.get("pick_ticks", 10)
        self.drop = costs.get("drop_ticks", 5)
        self.loss = costs.get("item_loss_per_tick", 0.02)
        self.hloss = costs.get("health_loss_per_tick", 2.0)
        self.end_share = rules.get("end_share", 0.5)
        self.hist = []
        self.skip = {}
        self.force_fire = False
        self.ptpc_learned = None
        self.pending_home = None
        self.T_risk = INF

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    h = obs.get("home") or {}
                    return ("home", True) if h.get("cells_away") is None else ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------ helpers
    def _nbrs(self, c):
        for di, dj in N4:
            yield (c[0] + di, c[1] + dj)

    def _bfs(self, sources, passable):
        dist = {}
        dq = deque()
        for s in sources:
            if s not in dist:
                dist[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            d = dist[c] + 1
            for n in self._nbrs(c):
                if n in passable and n not in dist:
                    dist[n] = d
                    dq.append(n)
        return dist

    def _lex(self, sources):
        """Shortest routes over all floor (fire allowed); key (steps, burning cells entered)."""
        dist = {}
        heap = []
        for c, b in sources:
            key = (0, b)
            if c not in dist or key < dist[c]:
                dist[c] = key
                heapq.heappush(heap, (0, b, c))
        while heap:
            s, b, c = heapq.heappop(heap)
            if dist.get(c) != (s, b):
                continue
            for n in self._nbrs(c):
                if n not in self.floor:
                    continue
                nk = (s + 1, b + (1 if n in self.burning else 0))
                if n not in dist or nk < dist[n]:
                    dist[n] = nk
                    heapq.heappush(heap, (nk[0], nk[1], n))
        return dist

    def _latest(self, tpc_x, margin):
        L = {}
        heap = []
        for c in self.safe:
            v = min(self.E.get(c, INF) - margin, self.T_end - self.drop)
            if v >= self.tick:
                L[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if L.get(c) != v:
                continue
            for n in self._nbrs(c):
                if n not in self.walk:
                    continue
                cand = min(v - tpc_x, self.E.get(n, INF) - margin)
                if cand >= self.tick and cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(heap, (-cand, n))
        return L

    def _fwd(self, start, t0, tpc_x, margin):
        arr = {start: t0}
        dq = deque([start])
        while dq:
            c = dq.popleft()
            t = arr[c] + tpc_x
            if t > self.T_end:
                continue
            for n in self._nbrs(c):
                if n in self.walk and n not in arr and t <= self.E.get(n, INF) - margin:
                    arr[n] = t
                    dq.append(n)
        return arr

    def _home(self, pos, t, carrying):
        L = self.Lp if carrying else self.Ln
        tp = self.ptpc if carrying else self.tpc
        if pos in L and t <= L[pos] and pos in self.hd:
            return t + self.hd[pos] * tp + self.drop
        best = None
        for n in self._nbrs(pos):
            if n in L and n in self.hd and t + tp <= L[n]:
                f = t + tp + self.hd[n] * tp + self.drop
                if best is None or f < best:
                    best = f
        return best

    def _val(self, rec, t):
        v = rec["value"]
        if rec["burning"]:
            tb = self.tick
        else:
            tb = self.E.get(rec["cell"], INF)
        if t > tb:
            v -= rec["lr"] * (t - tb)
        return max(0.0, v)

    def _safe_spot(self, pos):
        c = pos
        if c not in self.hd:
            nb = [n for n in self._nbrs(c) if n in self.hd]
            if not nb:
                return c
            c = min(nb, key=lambda n: self.hd[n])
        for _ in range(100):
            d = self.hd[c]
            if d == 0:
                return c
            nxt = None
            for n in self._nbrs(c):
                if self.hd.get(n, INF) < d:
                    nxt = n
                    break
            if nxt is None:
                return c
            c = nxt
        return c

    def _disc(self, t):
        return max(0.3, 1.0 - 0.0008 * (t - self.tick))

    # ------------------------------------------------------------------ planning
    def _prepare(self, relaxed):
        re = self.rate_eff * (1.4 if relaxed else 1.0)
        E = {}
        for c in self.floor:
            if c in self.burning:
                E[c] = -INF
            else:
                d = self.fdist.get(c)
                E[c] = INF if d is None else self.tick + d * re
        self.E = E
        self.m_go0 = 2 if relaxed else 4
        self.Ln = self._latest(self.tpc, 3 if relaxed else 6)
        self.Lp = self._latest(self.ptpc, 5 if relaxed else 10) if self.has_people else {}

    def _options(self, pos, t, bag_n, carrying, items):
        opts = []
        if carrying:
            ht = self._home(pos, t, True)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
            return opts
        if bag_n:
            ht = self._home(pos, t, False)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
        m_go = self.m_go0 + (4 if bag_n else 0)
        arr = self._fwd(pos, t, self.tpc, m_go)
        for k, rec in items.items():
            is_p = rec["kind"] == "person"
            if is_p and bag_n:
                continue
            ci, cj = rec["cell"]
            best = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    r = (ci + di, cj + dj)
                    ta = arr.get(r)
                    if ta is None or r not in self.hd:
                        continue
                    if is_p:
                        td = ta + self.help
                        if td > self.E.get(r, INF) - m_go or td > self.Lp.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.ptpc + self.drop
                    else:
                        td = ta + self.pick
                        if td > self.E.get(r, INF) - m_go or td > self.Ln.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.tpc + self.drop
                    if best is None or fin < best[2]:
                        best = (r, td, fin, ta)
            if best is not None:
                v = self._val(rec, best[3])
                if v > 0.05:
                    opts.append(("get", k, best[0], best[1], best[2], v))
        return opts

    def _base(self, pos, t, bag_n, carrying, items, mode):
        opts = self._options(pos, t, bag_n, carrying, items)
        if not opts:
            return None
        if carrying:
            return opts[0]
        homes = [o for o in opts if o[0] == "home"]
        gets = [o for o in opts if o[0] == "get"]
        if bag_n == 0:
            if not gets:
                return None
            if mode == 1:
                ps = [o for o in gets if items.get(o[1], {}).get("kind") == "person"]
                if ps:
                    return max(ps, key=lambda o: o[5] / max(1.0, o[4] - t))
            return max(gets, key=lambda o: o[5] / max(1.0, o[4] - t))
        if not homes:
            return None
        hf = homes[0][4]
        best, bs = None, 0.0
        for o in gets:
            extra = max(1.0, o[4] - hf)
            sep = 2 * self.hd.get(o[2], 0) * self.tpc + self.pick + self.drop
            if extra <= sep and o[5] / extra > bs:
                best, bs = o, o[5] / extra
        return best if best is not None else homes[0]

    def _rollout(self, pos, t, bag_v, bag_n, carrying, items, first, mode):
        total = 0.0
        items = dict(items)
        act = first
        steps = 0
        while act is not None and steps < 25:
            steps += 1
            kind, k, r, td, fin, v = act
            if kind == "home":
                total += bag_v * self._disc(fin)
                bag_v, bag_n, carrying = 0.0, 0, False
                t = fin
                pos = self._safe_spot(pos)
            else:
                rec = items.pop(k, None)
                if rec is None:
                    break
                pos, t = r, td
                bag_v += v
                bag_n += 1
                if rec["kind"] == "person":
                    carrying = True
            act = self._base(pos, t, bag_n, carrying, items, mode)
        return total, t

    # ------------------------------------------------------------------ risky fallback
    def _risky(self, obs, pos, health, pids):
        out = self._lex([(pos, 0)])
        srcs = [(c, 1 if c in self.burning else 0) for c in self.floor if c[1] >= self.sfrom]
        if not srcs:
            return None
        back = self._lex(srcs)
        best = None
        for rec in obs.get("items", []):
            if rec.get("where") != "floor":
                continue
            val = float(rec.get("value") or 0.0)
            if val <= 0.1:
                continue
            k = rec["id"]
            if self.skip.get(k, -1) > self.tick:
                continue
            is_p = rec.get("kind") == "person" or k in pids
            tpx = self.ptpc if is_p else self.tpc
            act = self.help if is_p else self.pick
            start = rec.get("start", val) or val
            lr = start * (self.ploss if is_p else self.loss)
            cell = tuple(rec["cell"])
            burning_now = bool(rec.get("burning")) or cell in self.burning
            ci, cj = cell
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    r = (ci + di, cj + dj)
                    if r not in out or r not in back:
                        continue
                    so, bo = out[r]
                    sb, bb = back[r]
                    t_arr = self.tick + so * self.tpc
                    fin = t_arr + act + sb * tpx + self.drop
                    if fin > self.T_risk:
                        continue
                    base = (bo * self.tpc + bb * tpx) * self.hloss
                    if r in self.burning:
                        base += act * self.hloss
                    cost = 1.5 * base + (6 if (bo or bb) else 0)
                    if health - cost < 8:
                        continue
                    v = val
                    if burning_now:
                        v = val - lr * (t_arr - self.tick)
                    if v <= 0.1:
                        continue
                    score = v / max(1.0, fin - self.tick) - 0.0005 * cost
                    if best is None or score > best[0]:
                        best = (score, k, rec.get("cells_away") is None)
        if best is None:
            return None
        if best[2]:
            return ("get", best[1], True)
        return ("get", best[1])

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        self.tick = tick
        costs = obs.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", self.tpc)
        self.pick = costs.get("pick_ticks", self.pick)
        self.drop = costs.get("drop_ticks", self.drop)
        self.loss = costs.get("item_loss_per_tick", self.loss)
        self.hloss = costs.get("health_loss_per_tick", self.hloss)
        end_share = obs.get("end_share", self.end_share) or 0.5

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if res.get("done"):
                if last[0] == "home":
                    self.force_fire = False
                    ph = self.pending_home
                    if ph and ph[1] and ph[0]:
                        s = (res.get("ticks", 0) - self.drop) / float(ph[0])
                        if s > 0:
                            s = min(max(s, self.tpc), 6 * self.tpc)
                            self.ptpc_learned = s if self.ptpc_learned is None else 0.5 * (self.ptpc_learned + s)
            else:
                if last[0] == "get" and len(last) > 1:
                    self.skip[last[1]] = tick + 40
                elif last[0] == "home":
                    self.force_fire = True
        self.pending_home = None

        g = obs["grid"]
        walls = set(tuple(c) for c in g.get("walls", []))
        openc = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        sfrom = g.get("safe_rows_from", 11)
        self.sfrom = sfrom
        self.burning = burning
        self.floor = (openc | burning) - walls
        self.walk = openc - burning - walls
        self.safe = [c for c in self.walk if c[1] >= sfrom]

        robot = obs["robot"]
        pos = tuple(robot["cell"])
        in_fire = bool(robot.get("in_fire")) or pos in burning
        in_safe = bool(robot.get("in_safe"))
        health = float(obs.get("health") or 0.0)

        people = obs.get("people") or None
        self.has_people = bool(people)
        pids = set(people.get("ids") or []) if people else set()
        self.ploss = (people.get("loss_per_tick_in_fire", 0.05) if people else 0.05)
        self.help = (people.get("help_up_ticks", 20) if people else 20)
        pslow = (people.get("slow", 2) if people else 2)
        self.ptpc = self.ptpc_learned if self.ptpc_learned else self.tpc * pslow * 1.9

        bag = list(obs.get("bag") or [])
        bag_n = len(bag)
        bag_v = float(obs.get("bag_value") or 0.0)
        carrying = any(b in pids for b in bag)
        if people and bag_n and people.get("with_robot"):
            carrying = True

        # ---- fire model (calmer prior, blended with observed growth)
        self.fdist = self._bfs(list(burning), self.floor) if burning else {}
        n = len(burning)
        prior = 20.0
        if tick >= 20 and n >= 2:
            est = 0.6 * tick / math.sqrt(n / 2.0)
            w = min(1.0, n / 10.0)
            rate = w * est + (1.0 - w) * prior
        else:
            rate = prior
        self.rate_eff = min(40.0, max(10.0, rate))

        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        cap = tick + obs.get("ticks_left", 500 - tick) - 1
        t_share = INF
        if share > 0 and tick > 0:
            rem = end_share - share
            quad = tick * math.sqrt(end_share / share) - tick
            lin = INF
            old = None
            for (tt, ss) in self.hist:
                if tt <= tick - 30:
                    old = (tt, ss)
            if old is not None and share > old[1]:
                lin = rem / ((share - old[1]) / float(tick - old[0]))
            if share < 0.12:
                if lin < INF:
                    t_share = tick + max(quad, 0.6 * lin)
            else:
                t_share = tick + min(quad, 0.85 * lin)
        self.T_end = min(cap, t_share) - 3
        self.T_risk = min(cap, t_share) - 2

        self.hd = self._bfs(self.safe, self.walk)

        items = {}
        for rec in obs.get("items", []):
            if rec.get("where") != "floor":
                continue
            k = rec["id"]
            if self.skip.get(k, -1) > tick:
                continue
            if (rec.get("value") or 0) <= 0.05:
                continue
            if rec.get("cells_away") is None and not in_fire:
                continue
            kind = rec.get("kind", "item")
            if k in pids:
                kind = "person"
            start = rec.get("start", rec["value"])
            cell = tuple(rec["cell"])
            items[k] = {
                "cell": cell,
                "value": float(rec["value"]),
                "kind": kind,
                "burning": bool(rec.get("burning")) or cell in burning,
                "lr": start * (self.ploss if kind == "person" else self.loss),
            }

        # ---- safe plan
        for relaxed in (False, True):
            self._prepare(relaxed)
            opts = self._options(pos, tick, bag_n, carrying, items)
            if not opts:
                continue
            best = None
            for o in opts:
                val, tend = -1.0, 0
                for mode in (0, 1):
                    v2, t2 = self._rollout(pos, tick, bag_v, bag_n, carrying, items, o, mode)
                    if v2 > val:
                        val, tend = v2, t2
                key = val - 0.0001 * tend
                if best is None or key > best[0]:
                    best = (key, o)
            return self._command(best[1], obs, pos, in_fire, carrying)

        # ---- nothing safe
        if bag_n:
            return self._command(("home", None, None, None, None, 0.0), obs, pos, in_fire, carrying)
        left = any(r.get("where") == "floor" and (r.get("value") or 0) > 0.05 for r in obs.get("items", []))
        if not left or obs.get("ticks_left", 0) < 15:
            return None
        if in_fire:
            d = self._bfs([pos], self.floor)
            cands = [c for c in d if c in self.walk]
            if cands:
                tgt = min(cands, key=lambda c: (d[c], -c[1]))
                return ("go", tgt, True)
            return ("wait", 1)
        risky = None
        try:
            risky = self._risky(obs, pos, health, pids)
        except Exception:
            risky = None
        if risky is not None:
            return risky
        if not in_safe:
            tgt = self._safe_spot(pos)
            if tgt != pos and tgt in self.walk:
                return ("go", tgt)
        return ("wait", 10)

    def _command(self, o, obs, pos, in_fire, carrying):
        if o[0] == "home":
            h = obs.get("home") or {}
            cells = h.get("cells_away")
            if cells is None:
                cells = self.hd.get(pos)
            self.pending_home = (cells, carrying)
            if in_fire or self.force_fire or h.get("cells_away") is None:
                return ("home", True)
            return ("home",)
        k = o[1]
        rec = None
        for r in obs.get("items", []):
            if r.get("id") == k:
                rec = r
                break
        if rec is not None and rec.get("cells_away") is None:
            return ("get", k, True)
        return ("get", k)
```