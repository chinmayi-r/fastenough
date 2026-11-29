The recorded games show these patterns:

- **Batching paid off.** The best runs (rooms 100, 104, 107, 108) gathered almost every item in one trip and banked once, near the end. The reflex walks home after every pick.
- **Fetch threatened items first.** The planner went for items near the fire or beyond the doorway early, while their routes were still open (rooms 102, 107).
- **Big losses came from loaded bags.** Rooms 103, 105, 106 and 109 lost their bags by going into or past fire while carrying, or by heading for another item when no route home existed.
- **Wasted time at the end.** Rooms 100, 104 and 107 waited in the safe strip with nothing left to do. Room 107 even stood in fire there.

What this program does differently:

- **It batches.** It keeps fetching items as long as each item, plus the walk home from it, fits inside the time before the fire can cut that route.
  - It estimates that time by assuming the fire advances about one cell per 9 ticks.
  - The margin grows with the value already in the bag.
- **It ranks items by urgency.** The score is value per tick, raised for items close to fire or with a route home that will close soon.
- **It banks at once** when:
  - the route home is about to be cut,
  - the 50 % burn limit or the 500-tick cap is near, or
  - health is low.
- **It only crosses fire with an empty bag**, and only when the estimated health cost leaves a reserve. With a loaded bag and no fire-free way home, it goes straight home through fire.
- **It stops when nothing is left** (returns None) instead of waiting.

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
        self.fire_speed = 9.0  # ticks for the fire front to advance one cell
        self.skip_free = set()
        self.skip_fire = set()
        self.hist = []

    # ------------------------------------------------------------------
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

        # distance (4-neighbour) from fire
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
        BIG = 99

        def fdist(c):
            return fd.get(c, BIG)

        safe = [c for c in open_cells if c[1] >= safe_from]

        # fire-free walking distance to the safe strip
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

        # maximin safety: best (over routes home) of the smallest fire distance on the route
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
                if n in open_cells:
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
        floor = [it for it in items if it.get("where") == "floor" and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]

        if not bag and not floor:
            return None

        # time until the episode ends (cap or burn share)
        ticks_left = obs.get("ticks_left", 500 - tick)
        t_end = ticks_left
        old = None
        for t, s in self.hist:
            if t >= tick - 40:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            t_end = min(t_end, (end_share - share) / rate)

        open_cells, burning, fdist, dhome, S, safe, fire_dij = self._maps(obs)
        rc = tuple(obs["robot"]["cell"])
        fs = self.fire_speed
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
            s_r = S.get(rc, 0)
            if ht > s_r * fs - 10:
                return ("home",)

        # ---------------- fire-free candidates ----------------
        def reach(c):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        out.append(n)
            return out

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
            margin = 8.0 + (25.0 * bag_value / (bag_value + value) if bag_value > 0 else 0.0)
            if tg + hf + margin > s_it * fs:
                continue
            if tg + hf + 10 > t_end:
                continue
            fd_it = fdist(c)
            urg = 1.0 + 1.0 / (1.0 + fd_it) + 2.0 / (1.0 + s_it)
            score = value * urg / (tg + 0.3 * hf + 5.0)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best)

        if bag:
            return ("home",)

        # ---------------- empty bag: try through fire ----------------
        if health < 40:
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
            cost = fires * self.walk * self.hloss * 1.6 + 10
            if health - cost < 15:
                continue
            t_need = steps * self.walk + self.pick_t + self.drop_t
            if t_need + 15 > t_end:
                continue
            value = it.get("value") or 0.0
            if value <= 0.05:
                continue
            score = value / (t_need + 5.0 + cost)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best, True)
        return None
```