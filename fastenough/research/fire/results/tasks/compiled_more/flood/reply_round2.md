The recorded games show three problems:
- **Bags lost to time or the 50 % burn end.** In room 114 the last trip ended "home [episode over]". In rooms 107 and 108 the slow agent waded deep while water slowed every later walk. Margins now grow with the trip length and with the amount of wet floor.
- **Long walks for items water had already drained.** Items now count their value at arrival, and a dry item next to water ranks higher before it gets wet.
- **Chaining several picks while carrying.** This sometimes cost value (112, 113). Chained picks are now capped at 3 per bag, need a short detour, and need the item and robot to be well clear of fire.
- **Endless failed "go" commands and standing in fire after the last bank** (rooms 110, 115). The program now steps out of fire once, then waits only while safe, or stops (returns None) because nothing more can be gained.
- **Kept from before:** routes are scored by real (wading-aware) ticks, the burn-end time is estimated from the fire's growth rate, it goes home through fire if the fire-free way closes, and an item whose "get" failed is skipped.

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
        self.go_fail = 0
        self.wet_hist = []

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

    # ---------- helpers ----------
    def _maps(self, obs):
        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        fl = obs.get("flood") or {}
        wet = set(tuple(c) for c in (fl.get("wet") or []))
        try:
            slow = float(fl.get("slow") or 1)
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
                nd = d + tpc * (slow if a in wet else 1)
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
            self.history = [h for h in self.history if tick - h[0] <= 80]
        if rate > 0:
            est = (end - share) / rate * 0.85
            return max(0.0, min(float(left), est))
        return float(left)

    def _item_home(self, cell, hd):
        best = INF
        for di, dj in NB9:
            v = hd.get((cell[0] + di, cell[1] + dj), INF)
            if v < best:
                best = v
        return best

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

    # ---------- main ----------
    def _decide(self, obs):
        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "home":
                if len(last) > 1 and last[1] is True:
                    if obs.get("bag") and not obs["robot"].get("in_safe"):
                        return ("home", True)
                else:
                    self.force_fire_home = True
            elif last[0] == "get" and len(last) > 1:
                self.skip.add(last[1])
            elif last[0] == "go":
                self.go_fail += 1

        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4) or 4
        drop_t = costs.get("drop_ticks", 5) or 5
        burn_loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        fl = obs.get("flood") or {}
        water_loss = fl.get("item_loss_per_tick") or 0.0

        opn, burning, wet, slow, safe_from = self._maps(obs)
        hd = self._home_dist(opn, burning, wet, slow, safe_from, tpc)
        fd = self._fire_dist(opn, burning, wet)
        eff_left = self._eff_left(obs)
        tick = obs.get("tick", 0) or 0

        # how fast the water is growing (share of open floor per tick)
        nopen = max(1, len(opn))
        self.wet_hist.append((tick, len(wet)))
        wet_rate = 0.0
        if len(self.wet_hist) >= 2:
            t0, w0 = self.wet_hist[0]
            if tick > t0:
                wet_rate = (len(wet) - w0) / float(tick - t0) / nopen
        wet_share = len(wet) / float(nopen)
        # extra slack as a fraction of trip time, because water makes later walks slower
        slack = 0.15 + min(0.35, wet_share * 0.5 + wet_rate * 100.0)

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
            cell = tuple(it["cell"])
            rate = 0.0
            if it.get("burning"):
                rate = burn_loss * start
            elif it.get("in_water") or cell in wet:
                rate = water_loss * start
            va = val - rate * ttg
            if va < 0.15:
                continue
            hb = self._item_home(cell, hd)
            if hb >= INF:
                continue
            threat = 1.0
            if not it.get("burning") and fd.get(cell, INF) <= 3:
                threat += 0.3
            if not it.get("in_water") and cell not in wet:
                for di, dj in NB9:
                    if (cell[0] + di, cell[1] + dj) in wet:
                        threat += 0.3
                        break
            cands.append((it, ttg, hb, va, threat, cell))

        # ----- carrying something -----
        if bag:
            if self.force_fire_home or home_ticks is None:
                self.force_fire_home = False
                return ("home", True)
            hr = hd.get(rc, INF)
            if hr >= INF:
                hr = home_ticks
            if (health >= 60 and fd.get(rc, INF) >= 4 and len(bag) < 3
                    and hr + drop_t + 30 < eff_left):
                best, bscore = None, 0.0
                for it, ttg, hb, va, threat, cell in cands:
                    extra = ttg + hb - hr
                    if extra > 20 or ttg > 20:
                        continue
                    if fd.get(cell, INF) < 5:
                        continue
                    T = ttg + hb + drop_t
                    if T * (1.0 + slack) + 25 > eff_left:
                        continue
                    sc = va * threat / (max(extra, 0) + 4.0)
                    if sc > bscore:
                        best, bscore = it, sc
                if best is not None and bscore > 0.06:
                    return ("get", best["id"])
            return ("home",)

        # ----- empty bag -----
        if robot.get("in_fire"):
            if self.go_fail < 3:
                target = self._escape(rc, opn, burning, hd)
                if target is not None:
                    return ("go", target, True)

        best, bscore = None, 0.0
        for it, ttg, hb, va, threat, cell in cands:
            T = ttg + hb + drop_t
            margin = 15 + (10 if fd.get(cell, INF) <= 3 else 0)
            if T * (1.0 + slack) + margin > eff_left:
                continue
            sc = va * threat / (T + 10.0)
            if sc > bscore:
                best, bscore = it, sc
        if best is not None:
            self.go_fail = 0
            return ("get", best["id"])

        # nothing worth fetching now
        anything = any(
            it.get("where") == "floor" and (it.get("value") or 0) > 0.15
            and it["id"] not in self.skip
            for it in obs.get("items", [])
        )
        if not anything or (obs.get("ticks_left") or 0) <= 20:
            return None
        if robot.get("in_fire"):
            return None
        return ("wait", 10)
```