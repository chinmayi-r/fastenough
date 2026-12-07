The recorded games show four things:

- **Batching pays.** The planner fills the bag with several items, usually the far half first, before walking home. Walking home after every pick wastes time.
- **Most lost value is a lost bag.** Rooms 105, 106 and 109 died crossing fire with a load. In room 103 the doorway closed on the far items.
- **Late items burn or soak.** Items left for later burn, or lose value in the flood water after the pipe bursts.
- **Health was still lost on the safe strip.** The planner stood in fire while waiting; room 107 ran its health to 0 there.

What this program does differently:

- **Predicts the fire.** It estimates when the fire will reach each cell from its distance to the burning cells. Wet cells never burn.
- **Fetches only items with a safe way home.** It plans the walk home from each item, checking that the path stays ahead of that predicted fire, and counts wading as slower walking.
- **Keeps batching while it fits.** It adds an item only if fetching it plus walking home still fits before the episode ends. The end is the earlier of the 500-tick cap and the projected 50 % burn. The safety margin grows with the value in the bag.
- **Ranks items by value per extra tick.** Burning, soaking or soon-to-burn items come first.
- **Crosses fire only with an empty bag,** and only when the estimated health for the round trip is well below what it has.
- **Steps out of fire** when it is standing in it.
- **Never crashes.** Each failed command is remembered so it is not retried at once, and every branch returns a command or None.

```python
import heapq
from collections import deque

S_FIRE = 14.0      # assumed ticks for the fire front to advance one cell
INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules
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
        # predicted fire arrival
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

    def _safe_home(self, start, t0, timed=True):
        """Ticks from start (at absolute time t0) to the safe strip and bank; None if no safe way."""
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
                if timed and tn + 2 >= self._arrival(n):
                    continue
                if tn < dist.get(n, INF):
                    dist[n] = tn
                    heapq.heappush(heap, (tn, n))
        return None

    def _cross(self, start, goal):
        """Least-fire route: (fire cells, steps) or None."""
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

    def _robot_dist(self, rc):
        dist = {rc: 0}
        dq = deque([rc])
        while dq:
            c = dq.popleft()
            for n in self._nb(c):
                if n in dist or n in self.burning:
                    continue
                dist[n] = dist[c] + 1
                dq.append(n)
        return dist

    def _reach_cell(self, item, rdist, rc):
        a, b = item["cell"]
        cells = [(a + di, b + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                 if (a + di, b + dj) in self.open]
        if not cells:
            return None
        reach = [c for c in cells if c in rdist]
        if reach:
            return min(reach, key=lambda c: rdist[c])
        return min(cells, key=lambda c: abs(c[0] - rc[0]) + abs(c[1] - rc[1]))

    def _deadline(self, obs):
        tick = obs["tick"]
        share = float(obs.get("burning_share") or 0.0)
        end_share = float(obs.get("end_share") or 0.5)
        left = obs.get("ticks_left")
        left = 500 - tick if left is None else left
        rate = 0.0
        if tick > 0:
            rate = share / tick
        old = None
        for t, s in self.hist:
            if t <= tick - 40:
                old = (t, s)
        if old is not None and tick > old[0]:
            rate = max(rate, (share - old[1]) / (tick - old[0]))
        t_half = INF
        if rate > 1e-6 and share > 0.02:
            t_half = (end_share - share) / rate
        return min(left, t_half)

    def _veff(self, it, t_get, costs):
        v = float(it.get("value") or 0.0)
        st = float(it.get("start") or v)
        if it.get("burning"):
            v -= float(costs.get("item_loss_per_tick", 0.02)) * st * t_get
        if it.get("in_water"):
            v -= self.water_loss * st * t_get
        return v

    def _urgency(self, it, t_get):
        u = 1.0
        c = tuple(it["cell"])
        if it.get("burning") or it.get("in_water"):
            u = 1.5
        elif self._arrival(c) < self.tick + t_get + 80:
            u = 1.4
        return u

    # ------------------------------------------------------------------
    def _decide(self, obs):
        self._setup(obs)
        tick = obs["tick"]
        self.hist.append((tick, float(obs.get("burning_share") or 0.0)))
        costs = obs.get("costs") or {}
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
        deadline = self._deadline(obs)
        rdist = self._robot_dist(rc)

        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0
                 and it.get("kind", "item") != "person"
                 and self.skip.get(it["id"], -1) < tick]

        # ---------------- carrying something ----------------
        if bag:
            if home_t is None or self.home_fail > 0:
                return ("home", True)
            margin = 15 + 50.0 * bagv / max(self.total, 1e-9)
            if robot.get("in_fire") or home_t + margin >= deadline:
                return ("home",)
            best, best_s = None, 0.0
            for it in items:
                t_get = it.get("ticks_to_get")
                if t_get is None:
                    continue
                rcell = self._reach_cell(it, rdist, rc)
                th = self._safe_home(rcell, tick + t_get)
                if th is None:
                    continue
                if t_get + th + margin > deadline:
                    continue
                v = self._veff(it, t_get, costs)
                if v <= 0.05:
                    continue
                detour = t_get + th - home_t
                s = v * self._urgency(it, t_get) / max(detour, 10.0)
                if s > best_s:
                    best, best_s = it, s
            if best is not None:
                return ("get", best["id"])
            return ("home",)

        # ---------------- empty bag ----------------
        if robot.get("in_fire"):
            target = None
            bd = INF
            for c in self.open:
                if c in self.burning:
                    continue
                d = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                if d < bd:
                    bd, target = d, c
            if target is not None and bd > 0:
                return ("go", target, True)

        best, best_s = None, 0.0
        for it in items:
            t_get = it.get("ticks_to_get")
            if t_get is None:
                continue
            rcell = self._reach_cell(it, rdist, rc)
            th = self._safe_home(rcell, tick + t_get)
            pen = 1.0
            if th is None:
                th = self._safe_home(rcell, tick + t_get, timed=False)
                pen = 0.5
                if th is None:
                    continue
            if t_get + th + 15 > deadline:
                continue
            v = self._veff(it, t_get, costs)
            if v <= 0.05:
                continue
            s = pen * v * self._urgency(it, t_get) / (t_get + 0.5 * th + 5.0)
            if s > best_s:
                best, best_s = it, s
        if best is not None:
            return ("get", best["id"])

        # fire crossing, only with an empty bag and enough health
        best, best_s = None, 0.0
        loss_h = float(costs.get("health_loss_per_tick", 2.0))
        for it in items:
            if it.get("ticks_to_get") is not None:
                continue
            a, b = it["cell"]
            goal = lambda c, a=a, b=b: max(abs(c[0] - a), abs(c[1] - b)) <= 1
            r1 = self._cross(rc, goal)
            if r1 is None:
                continue
            rcell = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (a + di, b + dj)
                    if c in self.open and (rcell is None or c in self.burning and rcell in self.burning):
                        if rcell is None or c not in self.burning:
                            rcell = c
            r2 = self._cross(rcell, lambda c: c[1] >= self.safe_from)
            if r2 is None:
                continue
            fires = r1[0] + r2[0]
            steps = r1[1] + r2[1]
            need = fires * 4 * loss_h * 1.6 + 15
            if need >= 0.7 * health:
                continue
            if steps * 4 + 25 > deadline:
                continue
            v = float(it.get("value") or 0.0)
            if v < 1.0:
                continue
            s = v / (steps * 4 + 10 + fires * 8)
            if s > best_s:
                best, best_s = it, s
        if best is not None:
            return ("get", best["id"], True)

        # nothing to do now; wait if some item is only temporarily skipped
        pending = [it for it in obs.get("items", [])
                   if it.get("where") == "floor" and (it.get("value") or 0) > 0
                   and self.skip.get(it["id"], -1) >= tick]
        if pending and deadline > 40:
            return ("wait", 10)
        return None
```