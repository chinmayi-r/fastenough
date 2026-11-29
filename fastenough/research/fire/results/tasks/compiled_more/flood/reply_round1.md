The recorded games show four ways the agent lost value:

- **Thinking time.** It stood still while thinking, up to 109 ticks per decision.
- **Bags lost.** It kept a loaded bag in the far half while fire closed the way home (rooms 103, 106, 109). It also stretched trips past the episode end (rooms 107 and 108, where items 98 or 106 ticks away were fetched).
- **Deaths for little value.** It crossed fire with an empty bag to fetch small items and died (rooms 101, 104, 105).
- **Water losses.** Flooding slowed its walks badly, and items sitting in water lost their value while it fetched other things.

What this program does differently:

- **Plans each trip in full.** It runs its own shortest-path search from the safe strip. The search avoids burning cells and charges the wading slowdown, so it knows what the walk home will really cost.
- **Ranks items by value per tick.** For each item it estimates the value on arrival after fire or water losses, divided by the whole trip time (walk there, pick, walk home, drop). Items near the fire or the water get extra urgency.
- **Only takes trips that fit.** A trip must fit in the ticks left, with a margin. Ticks left means the 500-tick cap or a forecast of when half the floor will have burnt, whichever comes first.
- **Banks after each pick, with one exception.** It adds a cheap nearby item to a loaded bag only when the detour is short, fire is far away and health is high.
- **Crosses fire only to save a loaded bag.** It never crosses fire to fetch an item. When it stands in fire with an empty bag, it steps out at once. When nothing is worth fetching, it waits safely instead of making risky moves.

```python
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB9 = [(di, dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)]
INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.force_fire_home = False
        self.history = []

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

    # ---------- helpers ----------
    def _maps(self, obs):
        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        fl = obs.get("flood") or {}
        wet = set(tuple(c) for c in (fl.get("wet") or []))
        slow = fl.get("slow") or 1
        try:
            slow = float(slow)
        except Exception:
            slow = 1.0
        safe_from = g.get("safe_rows_from", 11)
        return opn, burning, wet, slow, safe_from

    def _home_dist(self, opn, burning, wet, slow, safe_from, tpc):
        passable = opn - burning
        dist = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                dist[c] = 0
                pq.append((0, c))
        heapq.heapify(pq)
        while pq:
            d, b = heapq.heappop(pq)
            if d > dist.get(b, INF):
                continue
            for di, dj in NB4:
                a = (b[0] + di, b[1] + dj)
                if a not in passable:
                    continue
                step = tpc * (slow if a in wet else 1)
                nd = d + step
                if nd < dist.get(a, INF):
                    dist[a] = nd
                    heapq.heappush(pq, (nd, a))
        return dist

    def _fire_dist(self, opn, burning, wet):
        dist = {}
        q = deque()
        for c in burning:
            dist[c] = 0
            q.append(c)
        while q:
            c = q.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in opn and n not in wet and n not in dist:
                    dist[n] = dist[c] + 1
                    q.append(n)
        return dist

    def _eff_left(self, obs):
        tick = obs.get("tick", 0) or 0
        left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.history.append((tick, share))
        rate = 0.0
        if tick > 0 and share > 0:
            rate = share / float(tick)
            for t0, s0 in self.history:
                if tick - t0 >= 30:
                    r = (share - s0) / float(tick - t0)
                    if r > rate:
                        rate = r
                else:
                    break
            # keep history bounded but recent
            self.history = [h for h in self.history if tick - h[0] <= 80]
        if rate > 0:
            est = (end - share) / rate * 0.85
            return max(0.0, min(float(left), est))
        return float(left)

    def _item_home(self, cell, hd):
        best = INF
        for di, dj in NB9:
            c = (cell[0] + di, cell[1] + dj)
            v = hd.get(c, INF)
            if v < best:
                best = v
        return best

    # ---------- main ----------
    def _decide(self, obs):
        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "home":
                if len(last) > 1 and last[1] is True:
                    if obs.get("bag"):
                        return ("wait", 3) if obs["robot"].get("in_safe") else ("home", True)
                else:
                    self.force_fire_home = True
            elif last[0] == "get" and len(last) > 1:
                self.skip.add(last[1])

        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        burn_loss = costs.get("item_loss_per_tick", 0.02)
        fl = obs.get("flood") or {}
        water_loss = fl.get("item_loss_per_tick") or 0.0

        opn, burning, wet, slow, safe_from = self._maps(obs)
        hd = self._home_dist(opn, burning, wet, slow, safe_from, tpc)
        fd = self._fire_dist(opn, burning, wet)
        eff_left = self._eff_left(obs)

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        # candidate items
        cands = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it["id"] in self.skip:
                continue
            if it.get("kind", "item") == "person":
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            val = it.get("value", 0) or 0
            start = it.get("start", val) or val
            rate = 0.0
            if it.get("burning"):
                rate = burn_loss * start
            elif it.get("in_water"):
                rate = water_loss * start
            va = val - rate * ttg
            if va < 0.15:
                continue
            cell = tuple(it["cell"])
            hb = self._item_home(cell, hd)
            if hb >= INF:
                continue
            threat = 1.0
            if fd.get(cell, INF) <= 3 and not it.get("burning"):
                threat += 0.3
            if not it.get("in_water"):
                for di, dj in NB4:
                    if (cell[0] + di, cell[1] + dj) in wet:
                        threat += 0.3
                        break
            cands.append((it, ttg, hb, va, threat, cell))

        # ----- carrying something -----
        if bag:
            if self.force_fire_home or home_ticks is None:
                self.force_fire_home = False
                return ("home", True)
            hr = hd.get(rc, home_ticks)
            if hr >= INF:
                hr = home_ticks
            robot_fire = fd.get(rc, INF)
            if health >= 60 and robot_fire >= 4:
                best, bscore = None, 0.0
                for it, ttg, hb, va, threat, cell in cands:
                    extra = ttg + hb - hr
                    if extra > 24 or ttg > 20:
                        continue
                    if fd.get(cell, INF) < 4:
                        continue
                    if ttg + hb + drop_t + 30 > eff_left:
                        continue
                    sc = va * threat / (max(extra, 0) + 4.0)
                    if sc > bscore:
                        best, bscore = it, sc
                if best is not None and bscore > 0.05:
                    return ("get", best["id"])
            return ("home",)

        # ----- empty bag -----
        if robot.get("in_fire") and not robot.get("in_safe"):
            target = self._escape(rc, opn, burning, hd)
            if target is not None:
                return ("go", target, True)

        best, bscore = None, 0.0
        for it, ttg, hb, va, threat, cell in cands:
            T = ttg + hb + drop_t
            margin = 15 + (10 if fd.get(cell, INF) <= 3 else 0)
            if T + margin > eff_left:
                continue
            sc = va * threat / (T + 10.0)
            if sc > bscore:
                best, bscore = it, sc
        if best is not None:
            return ("get", best["id"])

        # nothing worth fetching now
        anything = any(
            it.get("where") == "floor" and (it.get("value") or 0) > 0.15
            for it in obs.get("items", [])
        )
        if not anything or (obs.get("ticks_left") or 0) <= 5:
            return None
        if robot.get("in_safe") and not robot.get("in_fire"):
            return ("wait", 10)
        target = self._nearest_safe(rc, hd, safe_from)
        if target is not None and target != rc:
            return ("go", target)
        return ("wait", 10)

    def _escape(self, rc, opn, burning, hd):
        seen = {rc}
        q = deque([rc])
        fallback = None
        while q:
            c = q.popleft()
            if c != rc and c not in burning:
                if hd.get(c, INF) < INF:
                    return c
                if fallback is None:
                    fallback = c
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in opn and n not in seen:
                    seen.add(n)
                    q.append(n)
        return fallback

    def _nearest_safe(self, rc, hd, safe_from):
        best, bd = None, INF
        for c, d in hd.items():
            if c[1] >= safe_from:
                m = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                if m < bd:
                    best, bd = c, m
        return best
```