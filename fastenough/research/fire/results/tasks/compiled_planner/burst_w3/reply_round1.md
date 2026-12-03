The recorded games show three things:

- **Gather, then bank once.** The planner carries several items per trip and banks once, instead of walking home after every pick as the reflex does.
- **Bags are lost to fire, not to bad choices.** They die on fire crossings while carrying a load (rooms 103, 105, 106) or fetch items while the fire closes the way home. Dying with an empty bag costs nothing, so a crossing is only worth it with an empty bag.
- **Time is wasted.** Items in water lose value while the robot fetches dry, safe ones, and long fetches for small items late in the episode cost a lot of time.

What this program does differently:

1. **Order of fetching.** It ranks items by value saved per tick of walking. Items near the fire, burning, or (after the burst) in water count for more. Items far from the fire are left for the trip home.
2. **When it banks.** It banks at once if the way home, kept at least 2 cells from the fire, is gone. It also banks if the deadline is near. The deadline is estimated from the growth of the burning share and the 500-tick cap.
3. **Each extra item must pay for its risk.** With a loaded bag, it fetches another item only if a buffered route home from that item exists. The item's value must also outweigh a risk charge that grows with the detour, the bag's value and the burning share.
4. **Fire crossings.** It crosses fire only with an empty bag and enough health. If no fire-free route home exists while carrying, it goes home through fire at once instead of collecting more.

```python
from collections import deque

INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()       # fire-free get failed
        self.fskip = set()      # fire-crossing get tried
        self.hist = []          # (tick, burning_share)
        self.home_fire_tried = False

    # ---------------- helpers ----------------
    @staticmethod
    def _nb4(c):
        i, j = c
        return ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1))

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

    def _home_map(self, open_set, fd, buf, safe_from):
        blocked = set(c for c in open_set if fd.get(c, INF) <= buf)
        d = {}
        q = deque()
        for c in open_set:
            if c[1] >= safe_from and c not in blocked:
                d[c] = 0
                q.append(c)
        while q:
            c = q.popleft()
            for n in self._nb4(c):
                if n in open_set and n not in blocked and n not in d:
                    d[n] = d[c] + 1
                    q.append(n)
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
                self.home_fire_tried = False
            elif last[0] == "get":
                if len(last) > 2 and last[2] is True:
                    self.fskip.add(last[1])
                else:
                    self.skip.add(last[1])

        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value") or 0.0
        health = obs.get("health", 100)
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        item_loss = costs.get("item_loss_per_tick", 0.02)
        flood = obs.get("flood")
        water_loss = flood.get("item_loss_per_tick", 0.01) if flood else 0.0

        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        robot = tuple(obs["robot"]["cell"])

        fd = self._fire_dist(open_set, burning)
        hm0 = self._home_map(open_set, fd, 0, safe_from)
        hm1 = self._home_map(open_set, fd, 1, safe_from)
        hm2 = self._home_map(open_set, fd, 2, safe_from)

        # ---- deadline estimate from fire growth ----
        rate = 0.0
        if tick > 0:
            old = None
            for (t, s) in self.hist:
                if tick - t <= 60 and tick - t >= 20:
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
        deadline = min(500.0, tick + 0.75 * max(0.0, t_end - tick))

        # ---- banking rules with a loaded bag ----
        if bag:
            if home_ticks is None:
                return ("home", True)
            if obs["robot"].get("in_safe"):
                return ("home",)
            if self._query(hm2, robot) is None:
                return ("home",)
            if tick + home_ticks + 12 >= deadline:
                return ("home",)

        # ---- choose an item (fire-free) ----
        best, best_score = None, -1.0
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it.get("kind", "item") == "person":
                continue
            if it.get("value", 0) <= 0 or it["id"] in self.skip:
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
                threat = 1.8
            else:
                f = fd.get(cell, 30)
                threat = 1.0 + 2.0 / (1.0 + f)
            cost = ttg + 0.3 * hfi
            score = proj * threat / (cost + 5.0)
            if score > best_score:
                best, best_score = it, score
        if best is not None:
            return ("get", best["id"])

        if bag:
            return ("home",)

        # ---- empty bag: consider crossing fire (death costs nothing banked) ----
        if health >= 60 and share < 0.42 and tick + 90 < deadline:
            rx, ry = robot
            cand, cs = None, -1.0
            for it in obs.get("items", []):
                if it.get("where") != "floor" or it.get("kind", "item") == "person":
                    continue
                if it.get("value", 0) < 1.0 or it["id"] in self.fskip:
                    continue
                if it.get("ticks_to_get") is not None and it["id"] not in self.skip:
                    continue
                m = abs(it["cell"][0] - rx) + abs(it["cell"][1] - ry)
                s = it["value"] / (m + 3.0)
                if s > cs:
                    cand, cs = it, s
            if cand is not None:
                self.fskip.add(cand["id"])
                return ("get", cand["id"], True)

        return None
```