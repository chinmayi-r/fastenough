The recorded games show four problems with the previous program, and this version changes each one:

- **It banked too early.** It went home after 1 to 3 items (rooms 102, 105, 106, 107, 108). The planner instead makes one long trip and banks once, as long as the way home stays open. This version plans the whole trip: it searches over which items to fetch and in what order, then banks once at the end.
- **It went to the wrong items first.** It took items next to the start or high-value items beside the fire (room 100 item 7, room 109 item 6). The planner clears the far side of the partition first, while the doorway is open, and picks up items near the safe strip on the way back. This version checks, for every item, whether the robot can still get home through cells the fire has not reached. It also prefers orders that visit threatened items early, because waiting shrinks their safety margin.
- **Fire timing.** This version estimates how fast the fire's leading edge advances in this room. From that it works out, for each cell, the latest time the robot can leave and still get home ahead of the fire. The safety margin grows with the value in the bag.
- **End of the episode.** It predicts when half the floor will have burned as tick × √(0.5 / share burning now), which fits the recorded games. Every plan must bank before then.
- **Unchanged:** walking through fire only with an empty bag and enough health, and walking home through fire when the fire-free route is gone.

```python
import heapq
import math
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
BIG = 1e6


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        costs = rules.get("costs") or {}
        self.walk = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.total = float(rules.get("total_value") or 0.0)
        self.src = None
        self.t0 = 0
        self.skip_free = set()
        self.skip_fire = set()

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    @staticmethod
    def _bfs(sources, passable):
        d = {}
        dq = deque()
        for s in sources:
            if s in passable and s not in d:
                d[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            dc = d[c] + 1
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in passable and n not in d:
                    d[n] = dc
                    dq.append(n)
        return d

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        health = float(obs.get("health", 100) or 0)

        if last is not None and result is not None and not result.get("done", True):
            if last[0] == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif last[0] == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip_free.add(last[1])

        total = float(obs.get("total_value") or self.total or 30.0)
        if total <= 0:
            total = 30.0
        alpha = total / 6000.0

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 0.05
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

        grid = obs["grid"]
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        cells = open_cells | burning
        free = cells - burning
        safe_from = grid.get("safe_rows_from", 11)
        rc = tuple(obs["robot"]["cell"])

        # ---- fire speed (ticks per cell of the fastest front), learned online
        if burning and self.src is None:
            self.src = set(burning)
            self.t0 = tick
        fs = 12.0
        if self.src:
            ds = self._bfs(self.src, cells)
            r = 0
            for c in burning:
                r = max(r, ds.get(c, 0))
            el = max(0, tick - self.t0)
            fs = (el + 36.0) / (r + 3.0)
        fsc = min(25.0, max(6.0, 0.8 * fs))

        fd = self._bfs(burning, cells) if burning else {}

        def A(c):
            if c in fd:
                return (fd[c] - 0.5) * fsc
            return BIG

        # ---- latest departure time from each cell to still get home ahead of fire
        m = 6.0
        L = {}
        heap = []
        for c in free:
            if c[1] >= safe_from:
                v = A(c) - m - self.drop_t
                L[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if L.get(c, -BIG) > v:
                continue
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in free:
                    cand = min(A(n) - m, v - self.walk)
                    if cand > L.get(n, -BIG):
                        L[n] = cand
                        heapq.heappush(heap, (-cand, n))

        safe_free = [c for c in free if c[1] >= safe_from]
        dhome = self._bfs(safe_free, free)

        # ---- when the episode will end
        tl = obs.get("ticks_left")
        if tl is None:
            tl = 500 - tick
        t_end = float(tl)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        end_share = float(obs.get("end_share", self.end_share) or self.end_share)
        if share > 0.005 and tick > 20:
            t_end = min(t_end, tick * math.sqrt(end_share / share) - tick)

        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---- protect the bag
        if bag:
            if ht is None:
                return ("home", True)
            if obs["robot"].get("in_fire"):
                return ("home",)
            if ht + 10 >= t_end:
                return ("home",)
            if health < 30:
                return ("home",)

        # ---- candidates reachable without fire
        cands = []
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            R = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in free:
                        R.append(n)
            if not R:
                continue
            Lk = max(L.get(n, -BIG) for n in R)
            if Lk <= -BIG / 2:
                continue
            hd = [dhome[n] for n in R if n in dhome]
            if not hd:
                continue
            cands.append({
                "id": k, "cell": c, "R": R, "tg": float(tg), "L": Lk,
                "A": max(A(n) for n in R), "Ai": A(c),
                "h": min(hd) * self.walk + self.drop_t,
                "v": float(it.get("value") or 0.0),
                "s": float(it.get("start") or it.get("value") or 0.0),
                "burn": bool(it.get("burning")),
            })
        cands.sort(key=lambda d: -d["v"] / (d["tg"] + 20.0))
        cands = cands[:9]
        n = len(cands)

        def value_at(d, t):
            if d["burn"]:
                return d["v"] - d["s"] * self.iloss * t
            return d["v"] - d["s"] * self.iloss * max(0.0, t - d["Ai"])

        def ok(d, t, vacc):
            extra = 4.0 + 16.0 * (bag_value + vacc) / total
            if t - self.pick_t > d["A"]:
                return False
            if t > d["L"] - extra:
                return False
            if t + d["h"] > t_end - 10:
                return False
            return True

        D = [[None] * n for _ in range(n)]
        for a in range(n):
            da = self._bfs(cands[a]["R"], free)
            for b in range(n):
                if a == b:
                    continue
                vals = [da[x] for x in cands[b]["R"] if x in da]
                if vals:
                    D[a][b] = min(vals)

        best = {}
        for a in range(n):
            d = cands[a]
            t = d["tg"]
            v = value_at(d, t)
            if v <= 0.05 or not ok(d, t, v):
                continue
            pen = max(0.0, 40.0 - (d["L"] - t))
            best[(1 << a, a)] = (t + pen, t, v, pen, a)

        if bag:
            bestJ = bag_value - alpha * (ht or 0)
        else:
            bestJ = 0.0
        best_first = None
        for mask in range(1, 1 << n):
            for la in range(n):
                st = best.get((mask, la))
                if st is None:
                    continue
                key, T, V, pen, first = st
                J = bag_value + V - alpha * (T + cands[la]["h"]) - alpha * pen
                if J > bestJ + 1e-9:
                    bestJ = J
                    best_first = first
                for nx in range(n):
                    if (mask >> nx) & 1:
                        continue
                    dd = D[la][nx]
                    if dd is None:
                        continue
                    d = cands[nx]
                    t = T + dd * self.walk + self.pick_t
                    v = value_at(d, t)
                    if v <= 0.05 or not ok(d, t, V + v):
                        continue
                    np_ = pen + max(0.0, 40.0 - (d["L"] - t))
                    k2 = (mask | (1 << nx), nx)
                    nk = t + np_
                    old = best.get(k2)
                    if old is None or nk < old[0]:
                        best[k2] = (nk, t, V + v, np_, first)

        if best_first is not None:
            return ("get", cands[best_first]["id"])
        if bag:
            return ("home",)

        # ---- empty bag: through fire, carefully
        if health < 50 or not floor:
            return None

        def fire_dij(sources):
            dist = {}
            h = []
            for c in sources:
                if c not in cells:
                    continue
                cost = (1 if c in burning else 0, 0)
                if c not in dist or cost < dist[c]:
                    dist[c] = cost
                    heapq.heappush(h, (cost, c))
            while h:
                cost, c = heapq.heappop(h)
                if dist.get(c) != cost:
                    continue
                for di, dj in NB4:
                    nn = (c[0] + di, c[1] + dj)
                    if nn in cells:
                        nc = (cost[0] + (1 if nn in burning else 0), cost[1] + 1)
                        if nn not in dist or nc < dist[nn]:
                            dist[nn] = nc
                            heapq.heappush(h, (nc, nn))
            return dist

        from_robot = fire_dij([rc])
        to_safe = fire_dij([c for c in cells if c[1] >= safe_from])
        bk, bs = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            value = float(it.get("value") or 0.0)
            if value < 1.5:
                continue
            c = tuple(it["cell"])
            R = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    nn = (c[0] + di, c[1] + dj)
                    if nn in cells:
                        R.append(nn)
            go = [from_robot[x] for x in R if x in from_robot]
            back = [to_safe[x] for x in R if x in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            dmg = (g[0] + 1.6 * b[0] + 1.5) * self.walk * self.hloss
            if health - dmg < 30:
                continue
            t_need = (g[1] + b[1]) * self.walk + self.pick_t + self.drop_t
            if t_need + 25 > t_end:
                continue
            sc = value / (t_need + 5.0 + dmg)
            if bs is None or sc > bs:
                bk, bs = k, sc
        if bk is not None:
            return ("get", bk, True)
        return None
```