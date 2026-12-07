The recorded games show four patterns:
- **The planner banks once.** It sweeps up many items in one trip and banks at the end. The previous program walked home after one or two picks, which wasted 40 to 100 ticks a trip.
- **It fetches the threatened items first.** These are items in the far half, or items whose route the fire will soon cut. It leaves items near the safe strip for last, because they stay reachable.
- **It skips items the fire will reach first.** The previous program chased item 7 next to the fire (room 100) and lost about 0.4.
- **The previous program banked too early.** Its fixed fire-speed guess made the way home look closed.

What the new program does:
- **Plans the whole trip each decision.** A small beam search over item orderings, with optional stops at home, keeps the plan with the best value minus a risk penalty. It sends only the plan's first command, then replans.
- **Models the fire.** Each cell gets a predicted ignition tick: its fire distance times a per-cell spread time, measured from how far the front moved between observations. Wet cells never ignite and block the fire.
- **Checks every pick against the way home.** One backward pass gives, for each cell, the latest tick it can be left and still reach the safe strip. A pick that misses this deadline is dropped. Small slack costs the carried value times a risk that shrinks as slack grows.
- **Handles the burst.** Wading costs extra time on every route. Items in water lose 1 % of their starting value per tick, and burning items lose 2 %, so both are fetched sooner.
- **Falls back when the plan is empty.** It tries an optimistic fetch, then a guarded walk through fire (only with an empty bag and health to spare), then waits.

```python
import math
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
BIG = 1e9


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        costs = rules.get("costs") or {}
        self.walk = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.hist = []
        self.prev = None
        self.samples = []
        self.fails = {}
        self.fire_fails = set()
        self.nbr = None

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._safe(obs)

    def _safe(self, obs):
        try:
            if obs.get("bag"):
                return ("home",)
            best = None
            for it in obs.get("items") or []:
                if (it.get("where") == "floor" and it.get("ticks_to_get") is not None
                        and (it.get("value") or 0) > 0.05 and it.get("kind", "item") != "person"):
                    if best is None or it["value"] > best["value"]:
                        best = it
            if best is not None:
                return ("get", best["id"])
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------
    def _dij(self, sources, passable, wet, slow, nbrs, reverse):
        dist = {}
        h = []
        for c, d0 in sources:
            if c in passable and d0 < dist.get(c, BIG):
                dist[c] = d0
                h.append((d0, c))
        heapq.heapify(h)
        W = self.walk
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, BIG):
                continue
            for di, dj in nbrs:
                n = (c[0] + di, c[1] + dj)
                if n not in passable:
                    continue
                if reverse:
                    step = W * (slow if n in wet else 1.0)
                else:
                    step = W * (slow if c in wet else 1.0)
                nd = d + step
                if nd < dist.get(n, BIG):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    def _bfs(self, start, passable, nbrs):
        d = {start: 0}
        dq = deque([start])
        while dq:
            c = dq.popleft()
            for di, dj in nbrs:
                n = (c[0] + di, c[1] + dj)
                if n in passable and n not in d:
                    d[n] = d[c] + 1
                    dq.append(n)
        return d

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = float(obs.get("tick") or 0)
        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share") or self.end_share)
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        has = len(bag) > 0
        bag_value = float(obs.get("bag_value") or 0.0)
        health = float(obs.get("health") or 0.0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
        home = obs.get("home") or {}
        home_t = home.get("ticks")

        if last is not None and result is not None and not result.get("done", True):
            kind = last[0]
            if kind == "home":
                if has:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif kind == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.fire_fails.add(k)
                else:
                    self.fails[k] = self.fails.get(k, 0) + 1

        if has and robot.get("in_fire"):
            return ("home",) if home_t is not None else ("home", True)
        if has and home_t is None:
            return ("home", True)
        if has and health < 30:
            return ("home",)

        # ---------------- the room ----------------
        grid = obs.get("grid") or {}
        open_c = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        allc = open_c | burning
        passable = open_c - burning
        safe_from = grid.get("safe_rows_from", 11)
        flood = obs.get("flood")
        wet = set()
        slow = 1.0
        wloss = 0.0
        if isinstance(flood, dict):
            wet = set(tuple(c) for c in flood.get("wet") or [])
            slow = float(flood.get("slow") or 1.0)
            wloss = float(flood.get("item_loss_per_tick") or 0.0)

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 0.05
                 and it.get("kind", "item") != "person"]

        # walking neighbourhood: calibrate once against the observation
        if self.nbr is None and rc in passable:
            b4 = self._bfs(rc, passable, N4)
            b8 = self._bfs(rc, passable, N8)
            e4 = e8 = 0.0
            cnt = 0
            for it in floor:
                ca = it.get("cells_away")
                if ca is None:
                    continue
                c = tuple(it["cell"])
                R = [(c[0] + di, c[1] + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)]
                d4 = [b4[r] for r in R if r in b4]
                d8 = [b8[r] for r in R if r in b8]
                if not d4 or not d8:
                    continue
                e4 += abs(min(d4) - ca)
                e8 += abs(min(d8) - ca)
                cnt += 1
            if cnt >= 2:
                self.nbr = N8 if e8 < e4 else N4
        nbrs = self.nbr or N4

        # fire distance (fire does not enter wet cells)
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in allc and n not in wet and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        # calibrate the fire speed (ticks per cell of the fastest front)
        if self.prev is not None:
            t0, fd0, b0 = self.prev
            dt = tick - t0
            if dt > 0:
                new = [fd0.get(c) for c in burning if c not in b0]
                new = [d for d in new if d]
                if new:
                    self.samples.append(dt / float(max(new)))
        self.prev = (tick, fd, burning)
        fs = (14.0 * 2 + sum(self.samples)) / (2 + len(self.samples))
        fs = max(7.0, min(25.0, fs))

        def tign(c):
            d = fd.get(c)
            if d is None:
                return BIG
            if d == 0:
                return tick - 1.0
            return tick + (d - 0.5) * fs

        # end of the episode
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = tick + float(ticks_left)
        old = None
        for t, s in self.hist:
            if t >= tick - 60:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            r = (share - old[1]) / (tick - old[0])
            if r > 0:
                t_end = min(t_end, tick + (end_share - share) / r)

        # latest tick at each cell from which home is still reachable
        W = self.walk
        L = {}
        h = []
        safe_cells = [c for c in passable if c[1] >= safe_from]
        for c in safe_cells:
            v = tign(c) - self.drop_t
            L[c] = v
            h.append((-v, c))
        heapq.heapify(h)
        while h:
            nv, c = heapq.heappop(h)
            v = -nv
            if v < L.get(c, -BIG):
                continue
            for di, dj in nbrs:
                n = (c[0] + di, c[1] + dj)
                if n not in passable:
                    continue
                step = W * (slow if n in wet else 1.0)
                cand = min(tign(n) - 1.0, v - step)
                if cand > L.get(n, -BIG):
                    L[n] = cand
                    heapq.heappush(h, (-cand, n))

        Hs = self._dij([(c, 0.0) for c in safe_cells], passable, wet, slow, nbrs, True)

        # ---------------- plan nodes ----------------
        pick = self.pick_t
        cand_items = [it for it in floor if it.get("ticks_to_get") is not None
                      and self.fails.get(it["id"], 0) < 2]
        cand_items.sort(key=lambda it: -(it.get("value") or 0))
        cand_items = cand_items[:10]
        nodes = []
        for it in cand_items:
            c = tuple(it["cell"])
            R = [(c[0] + di, c[1] + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                 if (c[0] + di, c[1] + dj) in passable]
            if not R:
                continue
            if c in passable:
                p = c
            else:
                p = min(R, key=lambda q: Hs.get(q, BIG))
            hp = Hs.get(p)
            val = float(it.get("value") or 0.0)
            start = float(it.get("start") or val)
            burn = bool(it.get("burning"))
            if burn:
                rate = start * self.iloss
            elif it.get("in_water"):
                rate = start * wloss
            else:
                rate = 0.0
            nodes.append({
                "id": it["id"], "cell": c, "R": R, "p": p,
                "L": L.get(p, -BIG),
                "H": (hp + self.drop_t) if hp is not None else None,
                "val": val, "rate": rate, "burning": burn, "tign": tign(c),
                "travR": max(0.0, float(it["ticks_to_get"]) - pick),
            })
        for nd in nodes:
            D = self._dij([(nd["p"], 0.0)], passable, wet, slow, nbrs, False)
            tr = []
            for o in nodes:
                ds = [D[r] for r in o["R"] if r in D]
                tr.append(min(ds) if ds else None)
            nd["trav"] = tr
            hv = [Hs[r] for r in nd["R"] if r in Hs]
            nd["travH"] = min(hv) if hv else None

        def risk(s):
            if s <= 0:
                return 0.6
            return 0.45 * math.exp(-s / 18.0)

        Lrob = L.get(rc, -BIG) if rc in passable else -BIG
        n = len(nodes)

        # ---------------- beam search over plans ----------------
        best_obj = None
        best_first = None
        if not has:
            best_obj = 0.0
        init = (-1, tick, bag_value, 0.0, 0, 0.0, None, 0, has)
        frontier = [init]
        BEAM = 60
        guard = 0
        while frontier and guard < 30:
            guard += 1
            cand = {}

            def add(st):
                pos, t, car, bk, mask, pen, first, homes, hb = st
                sc = bk + car - pen - 0.001 * (t - tick)
                key = (pos, mask, hb, homes > 0)
                old_ = cand.get(key)
                if old_ is None or sc > old_[0]:
                    cand[key] = (sc, st)

            for st in frontier:
                pos, t, car, bk, mask, pen, first, homes, hb = st
                for j in range(n):
                    if (mask >> j) & 1:
                        continue
                    nd = nodes[j]
                    if pos == -1:
                        tt = nd["travR"]
                    elif pos == -2:
                        tt = nd["travH"]
                    else:
                        tt = nodes[pos]["trav"][j]
                    if tt is None or nd["H"] is None:
                        continue
                    a = t + tt
                    if not nd["burning"] and a > nd["tign"] - 3:
                        continue
                    v = nd["val"] - nd["rate"] * (a - tick)
                    if v < 0.05:
                        continue
                    tp = a + pick
                    if tp + nd["H"] > t_end - 6:
                        continue
                    slack = nd["L"] - tp
                    if slack < 0:
                        continue
                    c2 = car + v
                    pen2 = pen + c2 * risk(slack)
                    f = first if first is not None else ("get", nd["id"])
                    add((j, tp, c2, bk, mask | (1 << j), pen2, f, homes, True))
                if hb and pos != -2 and homes < 2:
                    if pos == -1:
                        if home_t is None:
                            continue
                        tt = float(home_t)
                        pen2 = pen + car * risk(Lrob - t)
                    else:
                        tt = nodes[pos]["H"]
                        if tt is None:
                            continue
                        pen2 = pen
                    ta = t + tt
                    if pos != -1 and ta > t_end:
                        continue
                    f = first if first is not None else ("home",)
                    nb = bk + car
                    obj = nb - pen2 - 0.001 * (ta - tick)
                    if best_obj is None or obj > best_obj:
                        best_obj = obj
                        best_first = f
                    if mask != (1 << n) - 1:
                        add((-2, ta, 0.0, nb, mask, pen2, f, homes + 1, False))
            vals = sorted(cand.values(), key=lambda x: -x[0])[:BEAM]
            frontier = [s for _, s in vals]

        if best_first is not None:
            if best_first[0] == "home" and home_t is None:
                return ("home", True)
            return best_first
        if has:
            return ("home",) if home_t is not None else ("home", True)

        # ---------------- empty bag, no safe plan: optimistic fetch ----------------
        best, bs = None, None
        for it in floor:
            tg = it.get("ticks_to_get")
            if tg is None or self.fails.get(it["id"], 0) >= 2:
                continue
            c = tuple(it["cell"])
            R = [(c[0] + di, c[1] + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                 if (c[0] + di, c[1] + dj) in Hs]
            if not R:
                continue
            hb_ = min(Hs[r] for r in R) + self.drop_t
            val = float(it.get("value") or 0.0)
            if val < 0.3 or tick + tg + hb_ > t_end - 4:
                continue
            sc = val / (tg + hb_ + 20.0)
            if bs is None or sc > bs:
                best, bs = it["id"], sc
        if best is not None:
            return ("get", best)

        # ---------------- through fire ----------------
        if health >= 50 and floor:
            def fire_dij(sources):
                dist = {}
                hh = []
                for c in sources:
                    if c not in allc:
                        continue
                    cost = (1 if c in burning else 0, 0)
                    if c not in dist or cost < dist[c]:
                        dist[c] = cost
                        heapq.heappush(hh, (cost, c))
                while hh:
                    cost, c = heapq.heappop(hh)
                    if dist.get(c) != cost:
                        continue
                    for di, dj in nbrs:
                        nn = (c[0] + di, c[1] + dj)
                        if nn in allc:
                            nc = (cost[0] + (1 if nn in burning else 0), cost[1] + 1)
                            if nn not in dist or nc < dist[nn]:
                                dist[nn] = nc
                                heapq.heappush(hh, (nc, nn))
                return dist

            from_r = fire_dij([rc])
            to_safe = fire_dij([c for c in allc if c[1] >= safe_from])
            best, bs = None, None
            for it in floor:
                k = it["id"]
                if k in self.fire_fails:
                    continue
                c = tuple(it["cell"])
                R = [(c[0] + di, c[1] + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                     if (c[0] + di, c[1] + dj) in allc]
                go = [from_r[q] for q in R if q in from_r]
                back = [to_safe[q] for q in R if q in to_safe]
                if not go or not back:
                    continue
                g, b = min(go), min(back)
                fires = g[0] + b[0]
                steps = g[1] + b[1]
                cost = fires * W * self.hloss * 2.0 + 12
                if health - cost < 30:
                    continue
                t_need = steps * W + pick + self.drop_t
                if tick + t_need + 25 > t_end:
                    continue
                val = float(it.get("value") or 0.0)
                if val < 1.5:
                    continue
                sc = val / (t_need + 5.0 + cost)
                if bs is None or sc > bs:
                    best, bs = k, sc
            if best is not None:
                return ("get", best, True)

        if floor and float(ticks_left) > 25:
            return ("wait", 20)
        return None
```