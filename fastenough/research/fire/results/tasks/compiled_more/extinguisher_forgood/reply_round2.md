The recorded games show four ways the slow agent lost value:
- **Thinking time.** It stood still for 20 to 100 ticks at every decision. In room 103 that standing cost 92 health beside the fire.
- **Late or wasted sprays.** It sprayed late, or at the wrong place. Yet where it sprayed the fire early (rooms 109 and 107), the burning share almost stopped growing.
- **Bags carried through fire.** It had to cross fire with full bags (rooms 100, 102 and 103) and lost one of them.
- **Trips that could not finish.** It started trips that could not be banked before the fire reached 50 % or the clock ran out (rooms 101, 106 and 108).

This program changes the following:
1. While the fire is small enough that the remaining charges could cover it, it takes the extinguisher at once and sprays wherever the most burning cells are. Putting the fire out early is worth more than anything else.
2. When the fire is too large for that, it sprays only a cheap, dense patch close by, or a patch that blocks the way home when health is low.
3. It estimates when the episode will end from how fast the burning share is growing, and starts a trip only if the bag can be banked well before then.
4. It works out the walk from each item to the safe strip itself, so it can see whether a trip and its return fit in the time left.
5. It carries several items per trip only when that is cheap and safe: the extra item is a small detour, it is far from the fire, and the bag can still be banked in time. With no fire left, it fills the bag freely.
6. With a bag and no fire-free way home, it crosses fire (spraying first if health is low). With an empty bag, crossing fire is only a last resort, because only health is at risk.
7. A failed "get" is retried later, because a spray can reopen the route. Every branch returns a command, and an error inside the program falls back to a safe command.

```python
import math
from collections import deque


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = {}            # item id -> tick until which it is not tried
        self.bad_aims = set()     # spray aims that failed
        self.spray_fail = 0
        self.take_block = -1
        self.home_true_fail = 0
        self.fire_tried = set()   # items already tried through fire
        self.hist = []            # (tick, burning_share)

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
            return ("wait", 10)

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs["tick"]
        ticks_left = obs["ticks_left"]
        t_end = tick + ticks_left
        health = obs["health"]
        share = obs["burning_share"]
        end_share = obs.get("end_share") or 0.5
        rc = tuple(obs["robot"]["cell"])
        grid = obs["grid"]
        nx, ny = grid["nx"], grid["ny"]
        safe_from = grid.get("safe_rows_from", 11)
        burning = set(tuple(c) for c in grid["burning"])
        walls = set(tuple(c) for c in grid["walls"])
        open_ = set(tuple(c) for c in grid["open"])
        costs = obs["costs"]
        tpc = costs.get("ticks_per_cell", 4)
        drop = costs.get("drop_ticks", 5)
        ext = obs.get("extinguisher")
        bag = obs["bag"]
        home = obs["home"]

        # ---- learn from the last result --------------------------------
        last, res = obs["last_command"], obs["last_result"]
        if last is not None and res is not None and not res.get("done"):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                through = len(last) > 2 and last[2] is True
                self.skip[last[1]] = tick + (10 ** 6 if through else 25)
            elif kind == "spray" and len(last) > 1:
                try:
                    self.bad_aims.add((int(last[1][0]), int(last[1][1])))
                except Exception:
                    pass
                self.spray_fail += 1
            elif kind == "take":
                self.take_block = tick + 30
            elif kind == "home":
                if len(last) > 1 and last[1] is True:
                    self.home_true_fail += 1

        # ---- projected end of the episode -------------------------------
        self.hist.append((tick, share))
        rate = 0.0
        ref = None
        for (t0, s0) in self.hist:
            if t0 >= tick - 80:
                ref = (t0, s0)
                break
        if ref is not None and tick - ref[0] >= 15:
            rate = max(0.0, (share - ref[1]) / float(tick - ref[0]))
        elif burning:
            rate = 0.002
        deadline = t_end
        if rate > 1e-6:
            deadline = min(deadline, tick + 0.8 * (end_share - share) / rate)

        # ---- distance to the safe strip from every cell (4-connected) ---
        passable = (open_ - burning) - walls
        dist = {}
        dq = deque()
        for c in passable:
            if c[1] >= safe_from:
                dist[c] = 0
                dq.append(c)
        while dq:
            c = dq.popleft()
            d = dist[c] + 1
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dx, c[1] + dy)
                if n in passable and n not in dist:
                    dist[n] = d
                    dq.append(n)

        def home_from(cell):
            best = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    d = dist.get((cell[0] + dx, cell[1] + dy))
                    if d is not None and (best is None or d < best):
                        best = d
            if best is None:
                return None
            return best * tpc + drop

        def near_fire(cell):
            if not burning:
                return 99
            return min(max(abs(cell[0] - b[0]), abs(cell[1] - b[1])) for b in burning)

        # ---- spray helpers ----------------------------------------------
        charges = 0
        can_spray = False
        if ext and burning and ticks_left > 30 and self.spray_fail < 4:
            charges = ext.get("charges") or 0
            if charges > 0:
                if ext.get("held"):
                    can_spray = True
                elif ext.get("cells_away") is not None and tick >= self.take_block:
                    can_spray = True
        radius = 2.0
        if ext and ext.get("radius") is not None:
            radius = float(ext["radius"])
        R = int(math.floor(radius))
        offsets = [(dx, dy) for dx in range(-R, R + 1) for dy in range(-R, R + 1)
                   if dx * dx + dy * dy <= radius * radius + 1e-9]
        per_spray = len(offsets)

        def best_aim(filt=None):
            seen = set()
            best = None
            for b in burning:
                for dx, dy in offsets:
                    a = (b[0] + dx, b[1] + dy)
                    if a in seen:
                        continue
                    seen.add(a)
                    if not (0 <= a[0] < nx and 0 <= a[1] < ny):
                        continue
                    if a in walls or a in self.bad_aims:
                        continue
                    if filt is not None and not filt(a):
                        continue
                    cov = 0
                    for ox, oy in offsets:
                        if (a[0] + ox, a[1] + oy) in burning:
                            cov += 1
                    if cov == 0:
                        continue
                    key = (cov, -(abs(a[0] - rc[0]) + abs(a[1] - rc[1])))
                    if best is None or key > best[0]:
                        best = (key, a)
            if best is None:
                return 0, None
            return best[0][0], best[1]

        # ---- 1. bag but no fire-free way home ---------------------------
        if bag and home is None:
            if self.home_true_fail >= 2:
                return None
            if can_spray and health < 70:
                cov, aim = best_aim(lambda a: abs(a[0] - rc[0]) + abs(a[1] - rc[1]) <= 5
                                    and a[1] >= rc[1] - 1)
                if aim is not None:
                    return ("spray", (int(aim[0]), int(aim[1])))
            return ("home", True)

        home_ticks = home["ticks"] if home else None

        # ---- 2. bag and time is short -> bank now -----------------------
        if bag and home_ticks is not None and tick + home_ticks + 12 >= deadline:
            return ("home",)

        # ---- 3. containment: the fire is small enough to put out --------
        if can_spray and len(burning) <= per_spray * charges:
            cov, aim = best_aim()
            if aim is not None:
                return ("spray", (int(aim[0]), int(aim[1])))

        # ---- 4. big fire: cheap, dense spray nearby ----------------------
        if can_spray:
            cov, aim = best_aim(lambda a: abs(a[0] - rc[0]) + abs(a[1] - rc[1]) <= 6)
            if aim is not None and cov >= 7:
                return ("spray", (int(aim[0]), int(aim[1])))

        # ---- items --------------------------------------------------------
        floor = [it for it in obs["items"]
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.01
                 and it.get("kind", "item") != "person"]
        reach = []
        for it in floor:
            if it.get("ticks_to_get") is None:
                continue
            if self.skip.get(it["id"], -1) > tick:
                continue
            cell = tuple(it["cell"])
            hf = home_from(cell)
            reach.append((it, it["ticks_to_get"], hf, cell))

        if bag:
            # ---- 5. extend the trip or bank -----------------------------
            active = bool(burning)
            best = None
            for it, ttg, hf, cell in reach:
                if hf is None:
                    continue
                finish = tick + ttg + hf
                detour = ttg + hf - (home_ticks or 0)
                if not active:
                    if finish + 15 > t_end:
                        continue
                else:
                    if finish + 20 > deadline:
                        continue
                    if detour > 40 or health < 50 or share > 0.3:
                        continue
                    if near_fire(cell) < 4:
                        continue
                    if len(bag) >= 4:
                        continue
                key = it["value"] / float(max(detour, 0) + 10)
                if best is None or key > best[0]:
                    best = (key, it["id"])
            if best is not None:
                return ("get", best[1])
            return ("home",)

        # ---- 6. empty bag: choose the next item ---------------------------
        margin = 12
        best = None
        for it, ttg, hf, cell in reach:
            if hf is None:
                continue
            if tick + ttg + hf + margin > deadline:
                continue
            key = it["value"] / float(ttg + hf + 5)
            if best is None or key > best[0]:
                best = (key, it["id"])
        if best is not None:
            return ("get", best[1])
        # nothing safely bankable: try the most valuable one that fits the clock
        best = None
        for it, ttg, hf, cell in reach:
            back = hf if hf is not None else 30
            if tick + ttg + back + 5 > t_end:
                continue
            key = (it["value"], -ttg)
            if best is None or key > best[0]:
                best = (key, it["id"])
        if best is not None:
            return ("get", best[1])

        # spray to open the room again
        if can_spray:
            cov, aim = best_aim()
            if aim is not None and cov >= 2:
                return ("spray", (int(aim[0]), int(aim[1])))

        # last resort: through fire (only health at risk, the bag is empty)
        if health >= 60 and ticks_left > 60:
            cand = [it for it in floor if it["id"] not in self.fire_tried
                    and it["value"] >= 2 and self.skip.get(it["id"], -1) < 10 ** 6]
            if cand:
                it = max(cand, key=lambda x: (x["value"],
                                              -abs(x["cell"][0] - rc[0]) - abs(x["cell"][1] - rc[1])))
                self.fire_tried.add(it["id"])
                return ("get", it["id"], True)
        return None
```