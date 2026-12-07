The recorded games show four problems, and the program changes each one:

- **Short-sighted item choice.** The old program ranked items by value per tick, one step ahead. In rooms 113 and 118 it fetched cheap nearby items while valuable ones burned, and scored under half of the reflex. The planner thinks a whole trip ahead and banks once, late. The new program tries each item as the first pick. It then plays out a greedy trip, and one possible second trip, against a predicted fire front. It picks the first item whose plan banks the most.
- **Bags lost when the episode ended.** In rooms 115, 118 and 119 the bag was lost because half the floor burned sooner than expected. A straight-line projection of the burning share overestimates the time left. The new deadline is the earlier of the recent spread rate and a quadratic-growth estimate. The safety margin also grows with the bag's value.
- **Going home too late with a load.** The robot now banks as soon as the predicted fire front would close its fire-free route home, not only once it has closed.
- **The pipe burst.** Wading time, the water's value loss, and the fact that wet floor never burns now feed the route costs and the fire-front prediction.

Two things are unchanged: crossing fire is only tried with an empty bag, and the robot waits instead of quitting while items remain.

```python
import heapq
from collections import deque

S_FIRE = 13.0      # assumed ticks for the fire front to advance one cell
INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        tv = rules.get("total_value") if isinstance(rules, dict) else None
        self.total = float(tv) if tv else 1.0
        self.hist = []
        self.skip = {}
        self.home_fail = 0

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------
    def _setup(self, obs):
        g = obs["grid"]
        self.safe_from = g.get("safe_rows_from", 11)
        self.open = set(tuple(c) for c in g["open"])
        self.burning = set(tuple(c) for c in g["burning"])
        fl = obs.get("flood")
        if fl:
            self.wet = set(tuple(c) for c in (fl.get("wet") or []))
            self.slow = float(fl.get("slow") or 1.0)
            self.water_loss = float(fl.get("item_loss_per_tick") or 0.0)
        else:
            self.wet = set()
            self.slow = 1.0
            self.water_loss = 0.0
        self.tick = obs["tick"]
        arr = {}
        dq = deque()
        for c in self.burning:
            arr[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for n in self._nb(c):
                if n in arr or n in self.wet:
                    continue
                arr[n] = arr[c] + 1
                dq.append(n)
        self.arr = arr

    def _nb(self, c):
        i, j = c
        for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if n in self.open:
                yield n

    def _arrival(self, c):
        d = self.arr.get(c)
        if d is None:
            return INF
        return self.tick + d * S_FIRE

    def _step(self, c):
        return 4.0 * (self.slow if c in self.wet else 1.0)

    def _field(self, sources):
        """Reverse Dijkstra: ticks from each cell to the nearest source, and which source."""
        dist, org, heap = {}, {}, []
        for s in sources:
            if s in self.open and s not in self.burning and s not in dist:
                dist[s] = 0.0
                org[s] = s
                heap.append((0.0, s))
        heapq.heapify(heap)
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist.get(c, INF):
                continue
            for p in self._nb(c):
                if p in self.burning:
                    continue
                nd = d + self._step(p)
                if nd < dist.get(p, INF):
                    dist[p] = nd
                    org[p] = org[c]
                    heapq.heappush(heap, (nd, p))
        return dist, org

    def _safe_home(self, start, t0):
        if start is None:
            return None
        dist = {start: t0}
        heap = [(t0, start)]
        while heap:
            t, c = heapq.heappop(heap)
            if t > dist.get(c, INF):
                continue
            if c[1] >= self.safe_from:
                return t - t0 + 5
            st = self._step(c)
            for n in self._nb(c):
                if n in self.burning:
                    continue
                tn = t + st
                if tn + 2 >= self._arrival(n):
                    continue
                if tn < dist.get(n, INF):
                    dist[n] = tn
                    heapq.heappush(heap, (tn, n))
        return None

    def _cross(self, start, goal):
        if start is None:
            return None
        best = {start: (0, 0)}
        heap = [(0, 0, start)]
        while heap:
            f, s, c = heapq.heappop(heap)
            if (f, s) > best.get(c, (INF, INF)):
                continue
            if goal(c):
                return (f, s)
            for n in self._nb(c):
                nf = f + (1 if n in self.burning else 0)
                ns = s + 1
                if (nf, ns) < best.get(n, (INF, INF)):
                    best[n] = (nf, ns)
                    heapq.heappush(heap, (nf, ns, n))
        return None

    def _deadline(self, obs):
        tick = obs["tick"]
        share = float(obs.get("burning_share") or 0.0)
        end = float(obs.get("end_share") or 0.5)
        left = obs.get("ticks_left")
        left = 500 - tick if left is None else left
        t_lin = INF
        old = None
        for t, s in self.hist:
            if t <= tick - 30:
                old = (t, s)
        if old is not None and share > old[1] and tick > old[0]:
            rate = (share - old[1]) / (tick - old[0])
            t_lin = (end - share) / rate
        elif tick > 0 and share > 0:
            t_lin = (end - share) / (share / tick)
        t_quad = INF
        if share > 0.03 and tick > 0 and share < end:
            t_quad = 1.15 * tick * ((end / share) ** 0.5 - 1.0)
        return max(0.0, min(left, t_lin, t_quad))

    # ------------------------------------------------------------------
    def _val(self, k, tp):
        it = self.it[k]
        v = it["v"]
        L = self.item_loss * it["start"]
        if it["burning"]:
            v -= L * (tp - self.tick)
        else:
            a = self._arrival(it["cell"])
            if a < tp:
                v -= L * (tp - a)
        if it["water"]:
            v -= self.water_loss * it["start"] * (tp - self.tick)
        return max(v, 0.0)

    def _urg(self, k, tp):
        it = self.it[k]
        if it["burning"] or it["water"]:
            return 1.5
        if self._arrival(it["cell"]) < tp + 60:
            return 1.4
        return 1.0

    def _rollout(self, pos, t, bagv, avail, dl, trip):
        total = 0.0
        avail = set(avail)
        disc = 1.0 if trip == 0 else 0.85
        for _ in range(40):
            margin = 15 + 60.0 * bagv / max(self.total, 1e-9)
            hp = self.H.get(pos)
            best, bs, bdat = None, 0.0, None
            for k in avail:
                d = self.D[k].get(pos)
                if d is None:
                    continue
                sc = self.Do[k][pos]
                tp = t + d + 10
                hk = self.H.get(sc)
                if hk is None:
                    continue
                if tp + hk + 5 + margin > dl:
                    continue
                if self._arrival(sc) <= tp + 4:
                    continue
                v = self._val(k, tp)
                if v <= 0.05:
                    continue
                extra = max(0.0, hk - (hp if hp is not None else hk))
                s = v * self._urg(k, tp) / (d + 10 + 0.4 * extra)
                if s > bs:
                    best, bs, bdat = k, s, (sc, tp, v)
            if best is not None:
                avail.discard(best)
                pos, t = bdat[0], bdat[1]
                bagv += bdat[2]
                continue
            if bagv > 0:
                if hp is None or t + hp + 5 > dl:
                    return total
                total += disc * bagv
                bagv = 0.0
                t += hp + 5
                pos = self.Ho.get(pos, pos)
                trip += 1
                if trip >= 2:
                    return total
                disc = 0.85
                continue
            return total
        return total

    def _options(self, rc, tick, bagv, items, dl, empty):
        ids = [it["id"] for it in items]
        cands = []
        for it in items:
            k = it["id"]
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            sc = self.Do[k].get(rc)
            if sc is None:
                a, b = it["cell"]
                best_c, bd = None, INF
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        c = (a + di, b + dj)
                        if c in self.open and c not in self.burning:
                            dd = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                            if dd < bd:
                                bd, best_c = dd, c
                sc = best_c
                if sc is None:
                    continue
            tp = tick + ttg
            hk = self.H.get(sc)
            if hk is None:
                continue
            v = self._val(k, tp)
            if v <= 0.05:
                continue
            margin = 15 + 60.0 * (bagv + v) / max(self.total, 1e-9)
            if tp + hk + 5 + margin > dl:
                continue
            pen = 1.0
            if self._safe_home(sc, tp) is None:
                if not empty:
                    continue
                pen = 0.6
            rest = [x for x in ids if x != k]
            tot = pen * self._rollout(sc, tp, bagv + v, rest, dl, 0)
            if tot <= 0:
                continue
            g = v * self._urg(k, tp) / max(ttg, 10)
            cands.append((tot, g, k))
        if not cands:
            return None, 0.0
        top = max(c[0] for c in cands)
        near = [c for c in cands if c[0] >= top - 0.01 * self.total]
        pick = max(near, key=lambda c: (c[1], c[0]))
        return pick[2], pick[0]

    # ------------------------------------------------------------------
    def _decide(self, obs):
        self._setup(obs)
        tick = obs["tick"]
        self.hist.append((tick, float(obs.get("burning_share") or 0.0)))
        costs = obs.get("costs") or {}
        self.item_loss = float(costs.get("item_loss_per_tick", 0.02))
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if not res.get("done"):
                if last[0] == "get" and len(last) > 1:
                    self.skip[last[1]] = tick + 20
                if last[0] == "home":
                    self.home_fail += 1
            elif last[0] == "home":
                self.home_fail = 0

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        bag = obs.get("bag") or []
        bagv = float(obs.get("bag_value") or 0.0)
        health = float(obs.get("health") or 0.0)
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        rel = self._deadline(obs)
        dl = tick + rel

        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0
                 and it.get("kind", "item") != "person"
                 and self.skip.get(it["id"], -1) < tick]

        safe_cells = [c for c in self.open if c[1] >= self.safe_from]
        self.H, self.Ho = self._field(safe_cells)
        self.D, self.Do, self.it = {}, {}, {}
        for it in items:
            k = it["id"]
            a, b = it["cell"]
            src = [(a + di, b + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)]
            self.D[k], self.Do[k] = self._field(src)
            st = float(it.get("start") or it.get("value") or 0.0)
            self.it[k] = {"v": float(it.get("value") or 0.0), "start": st,
                          "burning": bool(it.get("burning")),
                          "water": bool(it.get("in_water")),
                          "cell": (a, b)}

        # ---------------- carrying something ----------------
        if bag:
            if home_t is None or self.home_fail > 0:
                return ("home", True)
            margin = 15 + 60.0 * bagv / max(self.total, 1e-9)
            if robot.get("in_fire") or home_t + margin >= rel:
                return ("home",)
            if self._safe_home(rc, tick) is None:
                return ("home",)
            k, tot = self._options(rc, tick, bagv, items, dl, False)
            sc = self.Ho.get(rc, rc)
            home_tot = bagv + self._rollout(sc, tick + home_t, 0.0,
                                            [it["id"] for it in items], dl, 1)
            if k is not None and tot > home_tot + 1e-6:
                return ("get", k)
            return ("home",)

        # ---------------- empty bag ----------------
        if robot.get("in_fire"):
            target, bd = None, INF
            in_safe = rc[1] >= self.safe_from
            for c in self.open:
                if c in self.burning:
                    continue
                d = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                if in_safe and c[1] < self.safe_from:
                    d += 3
                if d < bd:
                    bd, target = d, c
            if target is not None and bd > 0:
                return ("go", target, True)

        k, tot = self._options(rc, tick, 0.0, items, dl, True)
        if k is not None:
            return ("get", k)

        # fire crossing: only with an empty bag (nothing banked is at risk)
        best, best_s = None, 0.0
        loss_h = float(costs.get("health_loss_per_tick", 2.0))
        for it in items:
            if it.get("ticks_to_get") is not None:
                continue
            v = float(it.get("value") or 0.0)
            if v < 1.0:
                continue
            a, b = it["cell"]
            goal = lambda c, a=a, b=b: max(abs(c[0] - a), abs(c[1] - b)) <= 1
            r1 = self._cross(rc, goal)
            if r1 is None:
                continue
            rcell, bd = None, INF
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (a + di, b + dj)
                    if c in self.open:
                        d = abs(c[0] - rc[0]) + abs(c[1] - rc[1]) + (20 if c in self.burning else 0)
                        if d < bd:
                            bd, rcell = d, c
            r2 = self._cross(rcell, lambda c: c[1] >= self.safe_from)
            if r2 is None:
                continue
            fires = r1[0] + 2 * r2[0]
            steps = r1[1] + r2[1]
            need = fires * 4 * loss_h * 1.6 + 20
            if need >= 0.6 * health:
                continue
            if steps * 4 + 40 > rel:
                continue
            s = v / (steps * 4 + 10 + fires * 8)
            if s > best_s:
                best, best_s = it, s
        if best is not None:
            return ("get", best["id"], True)

        left = [it for it in obs.get("items", [])
                if it.get("where") == "floor" and (it.get("value") or 0) > 0
                and it.get("kind", "item") != "person"]
        if left and rel > 30:
            return ("wait", 10)
        return None
```