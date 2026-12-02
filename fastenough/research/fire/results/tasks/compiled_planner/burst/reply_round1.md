What the recorded games show, and what this program changes:

1. Banking once at the end of a long multi-item trip scored best (rooms 101, 102, 104, 107). The reflex walked home after every pick and wasted that time. This program fills the bag and banks once.
2. Bags were lost in three ways:
   - the robot stayed beyond the partition after its fire-free way home closed (rooms 103, 106);
   - it crossed fire with low health (rooms 105, 106, 109);
   - the fire reached 50 % of the floor while it was still out.
3. Before each fetch, the program estimates the ticks left until the 50 % end, using the recent fire slope with a margin. It also computes its own route home from the item, kept one cell away from the fire. It fetches an item only if fetching it and then getting home fits that budget.
4. If the fire-free way home vanishes while the bag is full, it goes home through fire at once instead of fetching more.
5. It walks through fire only with an empty bag, healthy, and when its route estimate crosses few burning cells both ways.
6. Item choice weighs the value expected on arrival (fire and water drain it), how close the fire is, the walk, and the extra walk home. Items near the fire go first, as the planner did.
7. Burst: once water appears, routes count wading as slow (2×, per the flood info), and home estimates get an extra margin because the flood keeps spreading (room 108 needed 65 ticks for a 37-tick estimate). Items in water lose value, which the scoring accounts for.
8. It banks on the way when it is next to the safe strip and the next fetch is long, as a cheap insurance.
9. It stops (None) instead of standing on the strip once nothing is worth fetching; every branch returns a legal command or None.

```python
import heapq
import math


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.total = float(rules.get("total_value", 1.0) or 1.0)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.skip = set()        # items whose fire-free get failed
        self.skip_fire = set()   # items whose through-fire get failed
        self.hist = []           # (tick, burning share)
        self.home_fire = False   # the plain home failed: use the fire route
        self.home_dead = False   # even the fire route home failed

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
            return None

    # ------------------------------------------------------------------
    @staticmethod
    def _nbrs4(c):
        i, j = c
        return ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1))

    def _dij(self, sources, open_, blocked, burning, wet, slow, fire_w, reverse):
        best = {}
        info = {}
        heap = []
        for s in sources:
            if s in open_ and s not in blocked:
                if s not in best:
                    best[s] = 0.0
                    info[s] = (0.0, 0)
                    heap.append((0.0, 0.0, 0, s))
        heapq.heapify(heap)
        while heap:
            w, t, f, c = heapq.heappop(heap)
            if w > best.get(c, math.inf) + 1e-9:
                continue
            for nb in self._nbrs4(c):
                if nb not in open_ or nb in blocked:
                    continue
                if reverse:
                    step = 4.0 * (slow if nb in wet else 1.0)
                else:
                    step = 4.0 * (slow if c in wet else 1.0)
                fn = f + (1 if nb in burning else 0)
                tn = t + step
                wn = tn + fire_w * fn
                if wn < best.get(nb, math.inf) - 1e-9:
                    best[nb] = wn
                    info[nb] = (tn, fn)
                    heapq.heappush(heap, (wn, tn, fn, nb))
        return info

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or self.end_share
        ticks_left = obs.get("ticks_left", 500) or 0
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        robot = obs["robot"]
        rc = tuple(robot["cell"])

        if not self.hist or self.hist[-1][0] != tick:
            self.hist.append((tick, share))

        # ---- results of the last command
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done", True):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip.add(last[1])
            elif kind == "home":
                if len(last) > 1 and last[1] is True:
                    self.home_dead = True
                else:
                    self.home_fire = True
        if not bag:
            self.home_fire = False

        if ticks_left <= 0:
            return None

        # ---- time until the episode ends (fire share or tick cap)
        rate_avg = share / tick if tick > 0 else 0.0
        recent = 0.0
        for t0, s0 in reversed(self.hist):
            if tick - t0 >= 25:
                recent = (share - s0) / max(1, tick - t0)
                break
        rate = max(rate_avg * 1.5, recent * 1.2, 0.001)
        t_fire_end = (end_share - share) / rate
        t_end = min(float(ticks_left), t_fire_end)
        budget = 0.8 * t_end - 5.0

        # ---- grid
        grid = obs["grid"]
        open_ = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        safe_from = grid.get("safe_rows_from", 11)
        flood = obs.get("flood")
        wet = set()
        slow = 1.0
        if flood:
            wet = set(tuple(c) for c in (flood.get("wet") or []))
            slow = float(flood.get("slow", 2) or 2)
        flood_factor = 1.35 if flood else 1.0
        costs = obs.get("costs") or {}
        burn_loss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        water_loss = float(flood.get("item_loss_per_tick", 0.01) or 0.01) if flood else 0.0

        buffer = set()
        for (i, j) in burning:
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    buffer.add((i + di, j + dj))

        safe_cells = [c for c in open_ if c[1] >= safe_from]
        home_buf = self._dij(safe_cells, open_, buffer, burning, wet, slow, 0.0, True)
        home_plain = self._dij(safe_cells, open_, burning, burning, wet, slow, 0.0, True)

        home = obs.get("home") or {}
        home_now = home.get("ticks")

        # ---- bag in hand but no fire-free way home: go now, through fire
        if bag:
            if home_now is None or self.home_fire:
                if self.home_dead:
                    return ("wait", 5)
                return ("home", True)
            # running out of time: bank now
            if home_now * flood_factor + 5 >= budget:
                return ("home",)

        def reach(cell):
            out = []
            ci, cj = cell
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (ci + di, cj + dj)
                    if c in open_:
                        out.append(c)
            return out

        def fire_dist(cell):
            if not burning:
                return 99
            ci, cj = cell
            return min(max(abs(ci - a), abs(cj - b)) for (a, b) in burning)

        items = obs.get("items") or []
        cands = []
        for it in items:
            if it.get("where") != "floor":
                continue
            if it.get("kind", "item") != "item":
                continue
            k = it["id"]
            if k in self.skip:
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            start = float(it.get("start", it.get("value", 0)) or 0)
            loss = 0.0
            if it.get("burning"):
                loss += burn_loss * start
            if it.get("in_water"):
                loss += water_loss * start
            vt = float(it.get("value", 0) or 0) - loss * ttg
            if vt <= 0.05:
                continue
            cell = tuple(it["cell"])
            rc_list = reach(cell)
            hk = min((home_buf[c][0] for c in rc_list if c in home_buf), default=math.inf)
            if hk == math.inf:
                hp = min((home_plain[c][0] for c in rc_list if c in home_plain), default=math.inf)
                if hp == math.inf:
                    continue
                if bag_value + vt > 0.15 * self.total:
                    hk = hp + 25.0
                else:
                    hk = hp + 10.0
            hk = hk * flood_factor + 5.0
            if ttg + hk > budget:
                continue
            d = fire_dist(cell)
            urg = 1.0 + 2.0 / (1.0 + d)
            if it.get("burning") or it.get("in_water"):
                urg += 1.0
            base_home = home_now if home_now is not None else hk
            delta = max(0.0, hk - base_home)
            score = vt * urg / (ttg + 0.5 * delta + 10.0)
            cands.append((score, -ttg, k, ttg, vt))

        if cands:
            cands.sort(reverse=True)
            _, _, k, ttg, vt = cands[0]
            # bank on the way if the strip is next door and the trip is long
            if bag and home_now is not None and home_now <= 13 and ttg >= 40 and bag_value >= 3.0:
                return ("home",)
            return ("get", k)

        if bag:
            return ("home",)

        # ---- empty bag, nothing reachable fire-free: maybe cross a little fire
        if health < 60 or self.home_dead:
            return None
        go = self._dij([rc], open_, set(), burning, wet, slow, 40.0, False)
        back = self._dij(safe_cells, open_, set(), burning, wet, slow, 40.0, True)
        best = None
        for it in items:
            if it.get("where") != "floor" or it.get("kind", "item") != "item":
                continue
            k = it["id"]
            if k in self.skip_fire:
                continue
            val = float(it.get("value", 0) or 0)
            if val < 1.5:
                continue
            cell = tuple(it["cell"])
            rcs = [c for c in reach(cell) if c in go]
            if not rcs:
                continue
            c_go = min(rcs, key=lambda c: go[c][0] + 40 * go[c][1])
            t_go, f_go = go[c_go]
            if c_go in home_plain:
                t_back, f_back = home_plain[c_go][0], 0
            elif c_go in back:
                t_back, f_back = back[c_go]
            else:
                continue
            fires = f_go + f_back
            if f_go > 3 or f_back > 1:
                continue
            if health - 16.0 * fires < 45:
                continue
            total_t = t_go + 10 + t_back * flood_factor + 5
            if total_t > budget:
                continue
            start = float(it.get("start", val) or val)
            vt = val - (burn_loss * start if it.get("burning") else 0.0) * (t_go + 10)
            if vt <= 0.5:
                continue
            sc = vt / (total_t + 20.0 * fires)
            if best is None or sc > best[0]:
                best = (sc, k)
        if best is not None:
            return ("get", best[1], True)
        return None
```