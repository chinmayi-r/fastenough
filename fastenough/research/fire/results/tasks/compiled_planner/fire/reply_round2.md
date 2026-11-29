The recorded games and last round's scores point to three fixes:

- **It quit early.** Last round's program banked once and then returned None in most rooms (115 ended at tick 37). With an empty bag it applied the strict fire-safety test, so nothing passed. Its mean was 0.44 against the reflex's 0.63.
- **The planner carries several items per trip.** It banks only when the way home or the clock gets tight, or the bag is full of value. That saves the walk home after each pick.
- **Carrying a bag through fire killed it.** The planner's deaths came from fetching through fire and then walking home through fire with the bag.

What this program does differently:

- **Empty bag:** it always fetches the best fire-free item. Value is discounted for burning, ranked by ticks to get it and bank it, and boosted when fire is close. So it never stops while something is reachable.
- **Carrying:** it adds another item only when that item's way home stays far enough from the fire and the estimated end of the episode allows it. Otherwise it banks.
- **Fire crossing:** only with an empty bag, high health and a short estimated stretch of burning cells. After such a pick it heads straight home.

```python
import heapq
from collections import deque


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.walk = costs.get("ticks_per_cell", 4) or 4
        self.pick_t = costs.get("pick_ticks", 10) or 10
        self.drop_t = costs.get("drop_ticks", 5) or 5
        self.hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        self.iloss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
        self.fs = 9.0  # ticks for the fire front to advance one cell (rough)
        self.skip_free = set()
        self.skip_fire = set()
        self.hist = []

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
    def _maps(self, obs):
        grid = obs["grid"]
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_cells |= burning
        safe_from = grid.get("safe_rows_from", 11)
        nb4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def fdist(c):
            return fd.get(c, 99)

        safe = [c for c in open_cells if c[1] >= safe_from]

        dhome = {}
        dq = deque()
        for c in safe:
            if c not in burning:
                dhome[c] = 0
                dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in burning and n not in dhome:
                    dhome[n] = dhome[c] + 1
                    dq.append(n)

        # maximin: best route home's smallest distance to fire
        S = {}
        heap = []
        for c in safe:
            if c not in burning:
                v = fdist(c)
                S[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if S.get(c, -1) > v:
                continue
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in burning:
                    cand = min(v, fdist(n))
                    if cand > S.get(n, -1):
                        S[n] = cand
                        heapq.heappush(heap, (-cand, n))

        def fire_dijkstra(sources):
            dist = {}
            h = []
            for c in sources:
                cost = (1 if c in burning else 0, 0)
                if c not in dist or cost < dist[c]:
                    dist[c] = cost
                    heapq.heappush(h, (cost, c))
            while h:
                cost, c = heapq.heappop(h)
                if dist.get(c) != cost:
                    continue
                for di, dj in nb4:
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        return open_cells, burning, fdist, dhome, S, safe, fire_dijkstra

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        self.hist.append((tick, share))
        end_share = obs.get("end_share", self.end_share) or self.end_share

        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        health = obs.get("health", 100) or 0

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

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]

        if not bag and not floor:
            return None

        # estimated ticks until the episode ends
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = float(ticks_left)
        old = None
        for t, s in self.hist:
            if t >= tick - 50:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate)

        open_cells, burning, fdist, dhome, S, safe, fire_dij = self._maps(obs)
        rc = tuple(obs["robot"]["cell"])
        fs = self.fs
        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---------------- protect the bag ----------------
        if bag:
            if ht is None:
                return ("home", True)
            if ht + 15 >= t_end:
                return ("home",)
            if health < 40:
                return ("home",)
            if obs["robot"].get("in_fire"):
                return ("home",)
            s_r = S.get(rc, 0)
            if ht + 6 > s_r * fs:
                return ("home",)

        def reach(c):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        out.append(n)
            return out

        # ---------------- fire-free candidates ----------------
        best, best_score = None, None
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = [n for n in reach(c) if n not in burning]
            if not rcs:
                continue
            hd = [dhome[n] for n in rcs if n in dhome]
            if not hd:
                continue
            hf = min(hd) * self.walk + self.drop_t
            s_it = max(S.get(n, 0) for n in rcs)
            value = it.get("value") or 0.0
            start = it.get("start") or value
            if it.get("burning"):
                value -= start * self.iloss * tg
            if value <= 0.05:
                continue
            total_t = tg + hf
            if total_t + 8 > t_end:
                continue
            if bag:
                # carrying: keep going only if the way home stays clear
                margin = 8.0 + 25.0 * bag_value / (bag_value + value)
                if total_t + margin > s_it * fs:
                    continue
                extra = max(1.0, tg + hf - (ht or 0))
                if value < 0.5 and extra > 40:
                    continue
                urg = 1.0 + 1.0 / (1.0 + fdist(c))
                score = value * urg / (extra + 10.0)
            else:
                fd_it = fdist(c)
                urg = 1.0 + 1.5 / (1.0 + fd_it) + 1.0 / (1.0 + s_it)
                score = value * urg / (total_t + 20.0)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best)

        if bag:
            return ("home",)

        # ---------------- empty bag: through fire ----------------
        if health < 50:
            return None
        from_robot = fire_dij([rc])
        to_safe = fire_dij(safe)
        best, best_score = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = reach(c)
            go = [from_robot[n] for n in rcs if n in from_robot]
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            cost = fires * self.walk * self.hloss * 1.8 + 12
            if health - cost < 25:
                continue
            t_need = steps * self.walk + self.pick_t + self.drop_t
            if t_need + 25 > t_end:
                continue
            value = it.get("value") or 0.0
            if value < 1.5:
                continue
            score = value / (t_need + 5.0 + cost)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best, True)
        return None
```