The recorded games and the last round's scores show four things:

- **Picking:** gathering many items in one trip and banking once beats banking after every pick, and grabbing the threatened or far items first pays. The last program does this and beat the reflex by 0.17 on average, so it stays.
- **Deaths:** all 4 of its deaths came from blind "get k True" fire crossings, and 3 of them were on the walk home, so the bag was lost.
- **Fire crossings:** they are now planned with a fire-weighted shortest path. The program counts the burning cells on the way to the item and on the way home again, inflates the count for fire growth, and crosses only if health covers the round trip with a margin and time allows.
- **Loaded crossings:** a crossing with a loaded bag is also allowed when it is cheap and the bag is small, as the planner did in room 101.
- **The burst:** once the flood appears, wet cells count as fire-proof but slow. Home and return estimates are weighted by wading (`slow`), items in water get more urgency, and their value loss is projected.
- **Deadline:** the deadline also respects the 500-tick cap after wading. Room 108 lost time to a 106-tick wade.
- **Retries and stopping:** failed fire-free gets are retried later if a fire-free route has reopened, which the flood can cause. When nothing is reachable and the bag is empty, the program stops.

```python
import heapq
from collections import deque

INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = {}          # item id -> tick a fire-free get failed
        self.fskip = set()      # fire-crossing get tried
        self.hist = []          # (tick, burning_share)

    # ---------------- helpers ----------------
    @staticmethod
    def _nb4(c):
        i, j = c
        return ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1))

    @staticmethod
    def _nb8(c):
        i, j = c
        out = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                out.append((i + di, j + dj))
        return out

    def _fire_dist(self, open_set, burning):
        d = {}
        q = deque()
        for c in burning:
            d[c] = 0
            q.append(c)
        while q:
            c = q.popleft()
            for n in self._nb4(c):
                if n in open_set and n not in d:
                    d[n] = d[c] + 1
                    q.append(n)
        return d

    def _home_map(self, open_set, fd, buf, safe_from, wet, slow):
        """Weighted (wading) distance in ticks-units of cells to the safe strip, avoiding cells near fire."""
        blocked = set(c for c in open_set if fd.get(c, INF) <= buf and c not in wet)
        d = {}
        h = []
        for c in open_set:
            if c[1] >= safe_from and c not in blocked:
                d[c] = 0.0
                h.append((0.0, c))
        heapq.heapify(h)
        while h:
            dc, c = heapq.heappop(h)
            if dc > d.get(c, INF):
                continue
            step = slow if c in wet else 1.0
            for n in self._nb4(c):
                if n in open_set and n not in blocked:
                    nd = dc + step
                    if nd < d.get(n, INF):
                        d[n] = nd
                        heapq.heappush(h, (nd, n))
        return d

    def _query(self, m, c):
        if c in m:
            return m[c]
        best = None
        for n in self._nb4(c):
            if n in m:
                v = m[n] + 1
                if best is None or v < best:
                    best = v
        return best

    def _fire_paths(self, sources, open_set, burning, near, wet):
        """Dijkstra minimizing fire exposure; returns cell -> (cost, burn_cells, steps)."""
        d = {}
        h = []
        for c in sources:
            if c in open_set or True:
                d[c] = (0.0, 0, 0)
                h.append((0.0, 0, 0, c))
        heapq.heapify(h)
        while h:
            cost, b, s, c = heapq.heappop(h)
            if d.get(c, (INF,))[0] < cost:
                continue
            for n in self._nb4(c):
                if n not in open_set:
                    continue
                nb = b
                add = 1.0
                if n in burning and n not in wet:
                    add += 10.0
                    nb += 1
                elif n in near and n not in wet:
                    add += 3.0
                nc = cost + add
                if nc < d.get(n, (INF,))[0]:
                    d[n] = (nc, nb, s + 1)
                    heapq.heappush(h, (nc, nb, s + 1, n))
        return d

    # ---------------- main ----------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs["tick"]
        share = obs.get("burning_share") or 0.0
        self.hist.append((tick, share))

        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "home":
                if len(last) > 1 and last[1] is True:
                    return None
            elif last[0] == "get":
                if len(last) > 2 and last[2] is True:
                    self.fskip.add(last[1])
                else:
                    self.skip[last[1]] = tick

        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value") or 0.0
        health = obs.get("health", 100) or 0
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        item_loss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)
        flood = obs.get("flood")
        water_loss = 0.0
        slow = 1.0
        wet = set()
        if flood:
            water_loss = flood.get("item_loss_per_tick", 0.01) or 0.0
            slow = float(flood.get("slow", 2) or 2)
            wet = set(tuple(c) for c in (flood.get("wet") or []))

        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        robot = tuple(obs["robot"]["cell"])
        in_safe = obs["robot"].get("in_safe")

        fd = self._fire_dist(open_set, burning)
        hm0 = self._home_map(open_set, fd, 0, safe_from, wet, slow)
        hm1 = self._home_map(open_set, fd, 1, safe_from, wet, slow)
        hm2 = self._home_map(open_set, fd, 2, safe_from, wet, slow)

        # ---- deadline estimate from fire growth ----
        rate = 0.0
        if tick > 0:
            old = None
            for (t, s) in self.hist:
                if 20 <= tick - t <= 60:
                    old = (t, s)
                    break
            if old is not None and tick > old[0]:
                rate = (share - old[1]) / float(tick - old[0])
            else:
                rate = share / float(tick)
        if rate > 1e-5:
            t_end = tick + (obs.get("end_share", 0.5) - share) / rate
        else:
            t_end = INF
        deadline = min(495.0, tick + 0.75 * max(0.0, t_end - tick))

        # ---- banking rules with a loaded bag ----
        if bag:
            if home_ticks is None:
                return ("home", True)
            if in_safe:
                return ("home",)
            if self._query(hm2, robot) is None:
                return ("home",)
            if tick + home_ticks * 1.15 + 12 >= deadline:
                return ("home",)

        # ---- choose an item (fire-free) ----
        best, best_score = None, -1.0
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it.get("kind", "item") == "person":
                continue
            if it.get("value", 0) <= 0:
                continue
            iid = it["id"]
            if iid in self.skip and tick - self.skip[iid] < 30:
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            cell = tuple(it["cell"])
            hd = self._query(hm1, cell)
            if hd is None and not bag:
                hd = self._query(hm0, cell)
            if hd is None:
                continue
            hfi = hd * tpc + 5
            if tick + ttg + hfi + 10 > deadline:
                continue
            start = it.get("start", it["value"])
            loss = 0.0
            if it.get("burning"):
                loss = item_loss * start
            elif it.get("in_water"):
                loss = water_loss * start
            proj = max(0.0, it["value"] - loss * ttg)
            if proj <= 0.05:
                continue
            if bag:
                extra = max(0.0, ttg + hfi - (home_ticks or 0))
                p = 0.001 + 0.01 * share
                if proj < p * extra * (bag_value + proj):
                    continue
            if it.get("burning"):
                threat = 2.5
            elif it.get("in_water"):
                threat = 2.2
            else:
                f = fd.get(cell, 30)
                threat = 1.0 + 2.0 / (1.0 + f)
                if flood and wet:
                    # water approaching: mild urgency
                    near_wet = any(n in wet for n in self._nb8(cell))
                    if near_wet:
                        threat += 0.5
            cost = ttg + 0.3 * hfi
            score = proj * threat / (cost + 5.0)
            if score > best_score:
                best, best_score = it, score
        if best is not None:
            return ("get", best["id"])

        # ---- fire crossing, planned ----
        cross = self._plan_cross(obs, open_set, burning, fd, wet, robot, safe_from,
                                 tpc, hloss, health, tick, deadline, bag, bag_value, slow)
        if cross is not None:
            return cross

        if bag:
            return ("home",)
        return None

    def _plan_cross(self, obs, open_set, burning, fd, wet, robot, safe_from,
                    tpc, hloss, health, tick, deadline, bag, bag_value, slow):
        share = obs.get("burning_share") or 0.0
        if share > 0.44:
            return None
        near = set(c for c in open_set if fd.get(c, INF) == 1)
        cand = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it.get("kind", "item") == "person":
                continue
            if it.get("value", 0) < 0.8 or it["id"] in self.fskip:
                continue
            cand.append(it)
        if not cand:
            return None
        from_robot = self._fire_paths([robot], open_set, burning, near, wet)
        safe_cells = [c for c in open_set if c[1] >= safe_from and c not in burning]
        if not safe_cells:
            return None
        from_home = self._fire_paths(safe_cells, open_set, burning, near, wet)
        best, bs = None, 0.0
        for it in cand:
            cell = tuple(it["cell"])
            reach = None
            for n in self._nb8(cell):
                if n in from_robot:
                    r = from_robot[n]
                    if reach is None or r[0] < reach[0][0]:
                        reach = (r, n)
            if reach is None:
                continue
            (c1, b1, s1), rc = reach
            back = from_home.get(rc)
            if back is None:
                continue
            c2, b2, s2 = back
            burn = b1 + b2
            steps = s1 + s2
            # fire grows during the trip: inflate exposure
            exp_burn = burn * 1.6 + 0.04 * steps + 0.5
            hcost = exp_burn * tpc * hloss
            if hcost + 18 > health:
                continue
            t_need = steps * tpc * (1.3 if wet else 1.0) + 25
            if tick + t_need > deadline:
                continue
            start = it.get("start", it["value"])
            loss = (obs.get("costs") or {}).get("item_loss_per_tick", 0.02) * start if it.get("burning") else 0.0
            proj = it["value"] - loss * s1 * tpc
            if proj <= 0.5:
                continue
            risk = hcost / max(1.0, health)
            if bag:
                # risking a loaded bag: only cheap crossings for something worth it
                if burn > 2 or risk > 0.35 or proj < 0.4 * bag_value:
                    continue
            s = proj * (1.0 - risk) / (steps + 5.0)
            if s > bs:
                best, bs = it, s
        if best is None:
            return None
        self.fskip.add(best["id"])
        return ("get", best["id"], True)
```