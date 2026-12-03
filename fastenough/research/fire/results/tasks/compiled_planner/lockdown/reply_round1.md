The recorded games show four patterns:

1. **Banking once pays.** The planner filled the bag and banked once in rooms 100, 101, 102, 104 and 107. Walking home after every pick, as the reflex does, wastes time. It banked early only when the fire grew fast (room 103).
2. **Repeating a failed command wastes decisions.** Room 105 sent "get through fire" at an unreachable item 21 times in a row (35 more decisions are not shown). Room 108 repeated the same failure 18 times. My program never re-sends a command that has already failed.
3. **Every health-0 death came from detours with a loaded bag.** In rooms 103, 106 and 109 the robot detoured with no fire-free route home, or chased a 1.0 item instead of banking. My program goes home as soon as the fire-free way home closes or health drops low, and only crosses fire to fetch an item with an empty bag and good health.
4. **The door deadline can be computed exactly.** If the alarm is off now, the door cannot shut for at least max(`earliest` − now, `warning`) ticks; once it is on, the deadline is given. A far-side item (rows 0 to 4) is fetched only if the walk there, the pick, and the walk back through the door fit before that. With `effect` "end", the whole bag must be banked before it.

**What the program does.** It picks the next item by value per tick, with a bonus for items that are burning. It skips any item it could not carry home before the predicted end, which uses the fire's measured growth rate, the 500-tick cap and the deadline. It rescues people with an empty bag, banking first if it has to. It steps on glass only when no glass-free route exists and the health cost is small. It stops instead of standing idle.

```python
"""Program for the lockdown family (alarm / glass / people, also runs on fire, wind, flood, burst)."""

import math


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # (item id, mode tuple) that failed
        self.hist = []           # (tick, burning share)
        self.home_fail = {}      # mode tuple -> tick of last failure
        self.waits = 0

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _cheb(a, b):
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    def _door_cells(self, obs):
        a = obs.get("alarm") or {}
        cells = a.get("door_cells")
        if cells:
            return [tuple(c) for c in cells]
        grid = obs.get("grid") or {}
        cells = [tuple(c) for c in grid.get("open", []) if c[1] == 5]
        return cells or [(7, 5)]

    def _dd(self, cell, door):
        return min(self._cheb(cell, d) for d in door)

    def _home_est(self, cell, door):
        i, j = cell
        if j < 5:
            return 4 * (self._dd(cell, door) + 6) + 5
        return 4 * max(11 - j, 0) + 5

    def _fire_time_left(self, obs):
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        if not self.hist or self.hist[-1][0] != tick:
            self.hist.append((tick, share))
        rate = 1e-4
        if tick > 0:
            rate = max(rate, share / tick)
        old = None
        for t, s in self.hist:
            if t <= tick - 30:
                old = (t, s)
        if old is not None and tick > old[0]:
            rate = max(rate, (share - old[1]) / (tick - old[0]))
        return max(0.0, (end - share) / rate * 0.75)

    # ------------------------------------------------------------------ main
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

    def _home_cmd(self, obs, tick):
        home = obs.get("home") or {}
        glass = obs.get("glass")
        health = obs.get("health", 100) or 0
        options = []
        if home.get("cells_away") is not None:
            options.append(("home",))
        if glass and glass.get("home_over_glass"):
            options.append(("home", "glass"))
        options.append(("home", True))
        if glass:
            options.append(("home", True, "glass"))
        for cmd in options:
            if self.home_fail.get(tuple(cmd[1:])) == tick:
                continue
            return cmd
        if self.waits < 30 and (obs.get("ticks_left") or 0) > 5:
            self.waits += 1
            return ("wait", 5)
        return None

    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and res and not res.get("done"):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                self.skip.add((last[1], tuple(last[2:])))
            elif kind == "home":
                self.home_fail[tuple(last[1:])] = tick

        robot = obs.get("robot") or {}
        rcell = tuple(robot.get("cell", (0, 0)))
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value") or self.rules.get("total_value") or 1.0
        health = obs.get("health", 100) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        home = obs.get("home") or {}
        home_ok = home.get("cells_away") is not None
        door = self._door_cells(obs)
        glass = obs.get("glass")
        people = obs.get("people") or {}
        alarm = obs.get("alarm")

        # a person being led out: bank now
        if people.get("with_robot"):
            return self._home_cmd(obs, tick)

        # time limits
        limit = min(float(ticks_left), self._fire_time_left(obs))
        door_open = True
        shut_in = 10 ** 6
        if alarm:
            door_open = bool(alarm.get("door_open", True)) and not alarm.get("passed")
            if door_open:
                if alarm.get("on") and alarm.get("ticks_to_deadline") is not None:
                    shut_in = alarm["ticks_to_deadline"]
                else:
                    earliest = alarm.get("earliest")
                    warning = alarm.get("warning") or 0
                    shut_in = max((earliest - tick) if earliest is not None else 0, warning)
            else:
                shut_in = 0
            if alarm.get("effect") == "end" and door_open:
                limit = min(limit, shut_in)

        robot_far = rcell[1] < 5
        margin = 15 + 30.0 * bag_value / max(total, 1e-9)

        # bank at once when in danger with a load
        if bag and (not home_ok or health < 40):
            return self._home_cmd(obs, tick)

        slow_p = people.get("slow") or 1.0
        dmg = (glass or {}).get("damage", 0) or 0

        best, best_score, best_is_person = None, -1.0, False
        for r in obs.get("items") or []:
            if r.get("where") != "floor":
                continue
            v = r.get("value", 0) or 0
            if v <= 0.05:
                continue
            k = r["id"]
            cell = tuple(r.get("cell", (0, 0)))
            is_person = r.get("kind") == "person"
            mode, t = None, None
            if r.get("cells_away") is not None and r.get("ticks_to_get") is not None \
                    and (k, ()) not in self.skip:
                mode, t = (), r["ticks_to_get"]
            else:
                og = r.get("over_glass")
                if glass and og and og.get("cells_away") is not None and (k, ("glass",)) not in self.skip:
                    pieces = og.get("pieces") or 0
                    if health - pieces * dmg > 40:
                        mode, t = ("glass",), 4 * og["cells_away"] + 10 + (pieces * 2)
            if mode is None:
                continue
            item_far = cell[1] < 5
            back = self._home_est(cell, door) * (slow_p if is_person else 1.0)
            if item_far:
                if not door_open:
                    continue
                to_door = 4 * self._dd(cell, door) * (slow_p if is_person else 1.0)
                if t + to_door + 10 >= shut_in:
                    continue
            elif robot_far:
                if not door_open or 4 * self._dd(rcell, door) + 10 >= shut_in:
                    continue
            if not home_ok and health < 60:
                continue
            if t + back + margin > limit:
                continue
            if is_person:
                score = v / (t + back + 10.0)
            else:
                score = v / (t + 15.0)
                if r.get("burning") or r.get("in_water"):
                    score *= 1.5
            if score > best_score:
                best, best_score, best_is_person = (k, mode), score, is_person

        if best is not None:
            if best_is_person and bag:
                return self._home_cmd(obs, tick)
            k, mode = best
            self.waits = 0
            return ("get", k) + mode

        if bag:
            return self._home_cmd(obs, tick)

        # bag empty, nothing reachable safely: try crossing fire for the best item
        if health >= 60 and share < end - 0.12 and ticks_left > 80:
            cand, cv = None, 0.0
            for r in obs.get("items") or []:
                if r.get("where") != "floor":
                    continue
                v = r.get("value", 0) or 0
                if v <= 0.5:
                    continue
                k = r["id"]
                cell = tuple(r.get("cell", (0, 0)))
                mode = (True, "glass") if glass else (True,)
                if (k, mode) in self.skip:
                    continue
                if cell[1] < 5 or robot_far:
                    if not door_open:
                        continue
                    est = 4 * self._cheb(rcell, cell) * 1.3 + 10 + 4 * self._dd(cell, door)
                    if est + 15 >= shut_in:
                        continue
                est = 4 * self._cheb(rcell, cell) * 1.3 + 10 + self._home_est(cell, door)
                if est + 20 > limit:
                    continue
                if v > cv:
                    cand, cv = (k, mode), v
            if cand is not None:
                return ("get", cand[0]) + cand[1]
        return None
```