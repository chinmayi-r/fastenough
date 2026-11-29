The recorded games point to six problems, and the program addresses each one:
- **Bags lost to fire (rooms 100, 102, 108, 109).** The agent carried 2 to 3 items while the fire closed its way home, or the 50 % end arrived first. The program banks by default. It adds one more pick only when it is close, saves time over a separate trip, and leaves a safety margin on the home route. The margin grows with the value in the bag.
- **Trapped behind the partition (rooms 103, 105, 107).** The agent went beyond the doorway while the wind was pushing fire across it. The program estimates when the fire reaches each cell, using faster spread downwind, slower upwind, and embers. Before the wind turns it also assumes spread could come from any side. It only starts a trip if the walk out and the walk back from the pickup cell both stay ahead of that estimate.
- **Fire speed unknown.** At each decision the program compares how many cells it predicted would burn with how many did, and adjusts its spread speed to match.
- **Episode ending with a full bag.** The program predicts the end tick (the 500-tick cap, the burning share trend, and its fire estimate). It skips any trip that would finish too close to it.
- **Fatal fire crossings (rooms 105, 106).** The program crosses fire with an empty bag only if at most 2 burning cells lie on the least-fire route, health stays high afterwards, and a fire-free way home exists from the item.
- **Standing in fire and idle waiting (rooms 103, 109).** The program steps out of fire at once, waits only on a safe-strip cell the fire will reach late, and stops when nothing of value is left.

```python
"""Wind-task program: fire-arrival model (wind, embers, unknown turn), adaptive spread speed,
safety-checked trips, banking by default with cautious batching, limited fire crossing."""

import math
import heapq
from collections import deque

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = float(costs.get("ticks_per_cell", 4))
        self.pick_t = float(costs.get("pick_ticks", 10))
        self.drop_t = float(costs.get("drop_ticks", 5))
        self.item_loss = float(costs.get("item_loss_per_tick", 0.02))
        self.hloss = float(costs.get("health_loss_per_tick", 2.0))
        self.end_share = float(self.rules.get("end_share", 0.5) or 0.5)
        self.base = 12.0
        self.prev = None
        self.hist = []
        self.skip = {}
        self.zero_fail = 0
        self.cells = set()
        self.burning = set()
        self.safe_from = 11

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                return ("home",) if h.get("ticks") is not None else ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and (i.get("value") or 0) > 0
                    and i.get("cells_away") is not None and i.get("kind", "item") != "person"]
            if todo:
                best = max(todo, key=lambda i: (i["value"], -(i.get("ticks_to_get") or 0)))
                return ("get", best["id"])
            if any(i.get("where") == "floor" and (i.get("value") or 0) > 0 for i in obs.get("items", [])):
                return ("wait", 10)
            return None
        except Exception:
            return None

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = int(obs.get("tick") or 0)
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            if last[0] == "get" and len(last) > 1:
                self.skip[last[1]] = tick + 25
            if not res.get("ticks"):
                self.zero_fail += 1
            else:
                self.zero_fail = 0
        else:
            self.zero_fail = 0
        if self.zero_fail >= 3:
            self.zero_fail = 0
            return ("wait", 5)

        g = obs["grid"]
        self.burning = set(tuple(c) for c in (g.get("burning") or []))
        self.cells = set(tuple(c) for c in (g.get("open") or [])) | self.burning
        self.safe_from = int(g.get("safe_rows_from", 11))

        T = self._fire_times(obs, tick)
        dl = self._deadline(obs, tick, T)

        robot = tuple(obs["robot"]["cell"])
        health = float(obs.get("health") or 0)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]
        total = float(obs.get("total_value") or 1.0) or 1.0
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        if obs.get("bag"):
            return self._with_bag(obs, tick, T, dl, robot, items, total, home_ticks)
        return self._empty(obs, tick, T, dl, robot, items, total, health)

    # ------------------------------------------------------------------ fire model
    def _dijkstra(self, vec, s, ember, jump, base):
        T = {c: INF for c in self.cells}
        h = []
        for c in self.burning:
            if c in T:
                T[c] = 0.0
                h.append((0.0, c))
        heapq.heapify(h)
        cap = 1000.0
        while h:
            t, c = heapq.heappop(h)
            if t > T[c] or t > cap:
                continue
            i, j = c
            for di, dj in DIRS:
                n = (i + di, j + dj)
                if n not in T:
                    continue
                if vec is not None:
                    dot = di * vec[0] + dj * vec[1]
                    cost = base / s if dot > 0 else (base * s if dot < 0 else base)
                else:
                    cost = base
                nt = t + cost
                if nt < T[n]:
                    T[n] = nt
                    heapq.heappush(h, (nt, n))
            if vec is not None and ember > 0 and jump > 0:
                n = (i + vec[0] * jump, j + vec[1] * jump)
                if n in T:
                    nt = t + 1.0 / ember
                    if nt < T[n]:
                        T[n] = nt
                        heapq.heappush(h, (nt, n))
        return T

    def _fire_times(self, obs, tick):
        w = obs.get("wind")
        vec, s, ember, jump, iso_off = None, 1.0, 0.0, 0, None
        if isinstance(w, dict) and w.get("vector") is not None:
            v = w["vector"]
            vec = (int(round(v[0])), int(round(v[1])))
            if vec == (0, 0):
                vec = None
            s = max(1.0, float(w.get("strength") or 1.0))
            ember = float(w.get("ember") or 0.0)
            jump = int(w.get("jump") or 0)
            latest = w.get("latest")
            if not w.get("turned") and latest is not None and tick < float(latest):
                iso_off = max(0.0, float(w.get("earliest") or 0) - tick)

        # calibrate spread speed against what actually burned
        if self.prev is not None:
            t0, vals = self.prev
            dt = tick - t0
            if dt >= 15:
                act = len(self.burning)
                if act >= 3:
                    pred = sum(1 for x in vals if x <= dt)
                    f = ((pred + 1.0) / (act + 1.0)) ** 0.5
                    f = min(1.4, max(0.7, f))
                    self.base = min(40.0, max(3.0, self.base * f))
                self.prev = None

        Tw = self._dijkstra(vec, s, ember, jump, self.base)
        if iso_off is not None:
            Ti = self._dijkstra(None, 1.0, 0.0, 0, self.base * 0.8)
            T = {c: min(Tw[c], iso_off + Ti[c]) for c in Tw}
        else:
            T = Tw
        if self.prev is None and self.burning:
            self.prev = (tick, list(T.values()))
        return T

    def _deadline(self, obs, tick, T):
        tl = obs.get("ticks_left")
        dl = float(tick + tl) if tl is not None else 500.0
        share = float(obs.get("burning_share") or 0.0)
        es = float(obs.get("end_share") or self.end_share)
        self.hist.append((tick, share))
        for t0, s0 in self.hist:
            if tick - 90 <= t0 <= tick - 15:
                r = (share - s0) / float(tick - t0)
                if r > 0:
                    dl = min(dl, tick + 0.8 * (es - share) / r)
                break
        nb = len(self.burning)
        N = nb / share if (share > 0.001 and nb > 0) else float(len(self.cells))
        need = int(math.ceil(es * N))
        vals = sorted(T.values())
        if 0 < need <= len(vals) and vals[need - 1] < INF:
            dl = min(dl, tick + vals[need - 1])
        return dl

    # ------------------------------------------------------------------ routes
    def _is_safe(self, c):
        return c[1] >= self.safe_from

    def _bfs(self, start, goal, avoid):
        if goal(start):
            return [start]
        prev = {start: None}
        q = deque([start])
        while q:
            c = q.popleft()
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n in prev or n not in self.cells:
                    continue
                if avoid and n in self.burning:
                    continue
                prev[n] = c
                if goal(n):
                    path = [n]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return path[::-1]
                q.append(n)
        return None

    def _bfs_dist(self, start):
        d = {start: 0}
        q = deque([start])
        while q:
            c = q.popleft()
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n in d or n not in self.cells or n in self.burning:
                    continue
                d[n] = d[c] + 1
                q.append(n)
        return d

    def _least_fire(self, start, goal):
        dist = {start: 0}
        prev = {start: None}
        h = [(0, start)]
        while h:
            dcur, c = heapq.heappop(h)
            if dcur > dist[c]:
                continue
            if goal(c):
                path = [c]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                path = path[::-1]
                nf = sum(1 for p in path[1:] if p in self.burning)
                return path, nf
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n not in self.cells:
                    continue
                nd = dcur + 1 + (100 if n in self.burning else 0)
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(h, (nd, n))
        return None, 0

    def _slack(self, path, t0, T):
        if not path:
            return INF
        return min(T.get(c, INF) - (t0 + self.tpc * k) for k, c in enumerate(path))

    def _reach_fn(self, cell):
        i, j = cell
        return lambda c: max(abs(c[0] - i), abs(c[1] - j)) <= 1

    def _vpick(self, it, tg, T):
        v = float(it.get("value") or 0)
        start = float(it.get("start") or v)
        cell = tuple(it["cell"])
        Ti = 0.0 if it.get("burning") else T.get(cell, INF)
        loss = self.item_loss * start * max(0.0, tg - Ti)
        return max(0.0, v - loss)

    # ------------------------------------------------------------------ bag carried
    def _with_bag(self, obs, tick, T, dl, robot, items, total, home_ticks):
        if home_ticks is None:
            return ("home", True)
        if robot in self.burning:
            return ("home",)
        hp = self._bfs(robot, self._is_safe, True)
        if hp is None:
            return ("home", True)
        s_now = self._slack(hp, 0, T)
        bag_val = float(obs.get("bag_value") or 0)
        if s_now < 20 or tick + home_ticks > dl - 10 or len(obs.get("bag") or []) >= 4:
            return ("home",)
        need = 30.0 + 60.0 * bag_val / total
        best, bs = None, 0.0
        for it in items:
            tg = it.get("ticks_to_get")
            if tg is None or tg > 30 or (it.get("value") or 0) <= 0.05:
                continue
            if self.skip.get(it["id"], -1) > tick:
                continue
            p = self._bfs(robot, self._reach_fn(tuple(it["cell"])), True)
            if not p:
                continue
            reach = p[-1]
            h2 = self._bfs(reach, self._is_safe, True)
            if not h2:
                continue
            th2 = self.tpc * (len(h2) - 1) + self.drop_t
            tot = tg + th2
            if tick + tot > dl - 15:
                continue
            sl = min(self._slack(p, 0, T), T.get(reach, INF) - tg, self._slack(h2, tg, T))
            if sl < need:
                continue
            extra = tot - home_ticks
            sep = 2 * self.tpc * (len(h2) - 1) + self.pick_t + self.drop_t
            if extra >= sep:
                continue
            v = self._vpick(it, tg, T)
            if v <= 0.05:
                continue
            sc = v / max(extra, 1.0)
            if sc > bs:
                best, bs = it, sc
        if best is not None:
            return ("get", best["id"])
        return ("home",)

    # ------------------------------------------------------------------ empty bag
    def _empty(self, obs, tick, T, dl, robot, items, total, health):
        if robot in self.burning:
            return self._escape(robot, T)

        for n_out, n_reach, n_home in ((10.0, 5.0, 20.0), (0.0, 0.0, 5.0)):
            best, bs = None, 0.0
            for it in items:
                tg = it.get("ticks_to_get")
                if tg is None or (it.get("value") or 0) <= 0.05:
                    continue
                if self.skip.get(it["id"], -1) > tick:
                    continue
                cell = tuple(it["cell"])
                p = self._bfs(robot, self._reach_fn(cell), True)
                if not p:
                    continue
                reach = p[-1]
                h2 = self._bfs(reach, self._is_safe, True)
                if not h2:
                    continue
                th2 = self.tpc * (len(h2) - 1) + self.drop_t
                tot = tg + th2
                if tick + tot > dl - 10:
                    continue
                if self._slack(p, 0, T) < n_out:
                    continue
                if T.get(reach, INF) - tg < n_reach:
                    continue
                if self._slack(h2, tg, T) < n_home:
                    continue
                v = self._vpick(it, tg, T)
                if v <= 0.05:
                    continue
                Ti = 0.0 if it.get("burning") else T.get(cell, INF)
                urg = 1.0 + max(0.0, 150.0 - Ti) / 150.0
                sc = v * urg / max(tot, 1.0)
                if sc > bs:
                    best, bs = it, sc
            if best is not None:
                return ("get", best["id"])

        # limited fire crossing for a valuable item
        if health >= 70:
            best, bs = None, 0.0
            for it in items:
                v = float(it.get("value") or 0)
                if v < 0.12 * total or v < 0.5:
                    continue
                if self.skip.get(it["id"], -1) > tick:
                    continue
                p, nf = self._least_fire(robot, self._reach_fn(tuple(it["cell"])))
                if p is None or nf == 0 or nf > 2:
                    continue
                reach = p[-1]
                hcost = self.tpc * self.hloss * nf + (self.pick_t * self.hloss if reach in self.burning else 0)
                if health - hcost < 45:
                    continue
                h2 = self._bfs(reach, self._is_safe, True)
                if not h2:
                    continue
                tg = self.tpc * (len(p) - 1) + self.pick_t
                tot = tg + self.tpc * (len(h2) - 1) + self.drop_t
                if tick + tot > dl - 20:
                    continue
                if self._slack(h2, tg, T) < 30:
                    continue
                vp = self._vpick(it, tg, T)
                if vp <= 0.5:
                    continue
                sc = vp / tot
                if sc > bs:
                    best, bs = it, sc
            if best is not None:
                return ("get", best["id"], True)

        return self._park(robot, T, items)

    def _escape(self, robot, T):
        def goal(c):
            return c not in self.burning and T.get(c, INF) >= 15
        p, _ = self._least_fire(robot, goal)
        if p is None or len(p) < 2:
            p, _ = self._least_fire(robot, lambda c: c not in self.burning)
        if p is None or len(p) < 2:
            return ("wait", 1)
        return ("go", p[-1], True)

    def _park(self, robot, T, items):
        anything = any((it.get("value") or 0) > 0.05 for it in items)
        inside = robot[1] >= self.safe_from
        Tr = T.get(robot, INF)
        if not inside or Tr < 40:
            d = self._bfs_dist(robot)
            best, bsc = None, -INF
            for c, k in d.items():
                if c[1] < self.safe_from:
                    continue
                sc = min(T.get(c, INF), 400.0) - 2.0 * k
                if sc > bsc:
                    best, bsc = c, sc
            if best is not None and best != robot:
                if not inside or min(T.get(best, INF), 400.0) > min(Tr, 400.0) + 20:
                    return ("go", best)
            if best is None and not inside and Tr < 30:
                p, _ = self._least_fire(robot, self._is_safe)
                if p is not None and len(p) >= 2:
                    return ("go", p[-1], True)
        if anything:
            return ("wait", 10)
        return None
```