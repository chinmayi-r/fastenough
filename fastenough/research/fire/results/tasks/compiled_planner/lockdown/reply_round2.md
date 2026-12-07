The recorded games and the last program's scores point to these fixes:

- **Bag size.** The planner fills the bag with many items and banks once. It fetches far-side items (rows 0 to 4) first while the doorway is open. It loses bags only after late walks through fire at low health (rooms 103, 106, 109). The new program keeps the single-trip greedy and adds a 1.3x priority for far-side items while the door can still shut.
- **Glass bug.** On the far side, `home.cells_away` is None when the only way home crosses the doorway glass. The old program read that as "no way home" and banked after every pick. Now the way home counts as open if `home_over_glass` is set.
- **Doorway glass.** If several crossings of the doorway would cost about 30 health or more, the robot sweeps one doorway cell once at the start.
- **Glass routes.** A glass route is only taken if health stays high after stepping on glass both there and back.
- **People.** With an empty bag, a reachable person comes first. With a full bag, the robot banks early if waiting any longer would leave too little time to fetch the person before the door shuts.
- **Alarm that ends the episode.** The robot banks while it can still reach the safe strip before the deadline.
- **Crossing fire.** A fire-crossing fetch needs health of at least 70, a valuable item, and enough time to get it home. Room 111 died this way, carrying a single item.

```python
"""Lockdown program, round 2 (alarm / glass / people; also runs on fire, wind, flood, burst)."""

import math


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.hist = []
        self.home_fail = {}
        self.clear_fail = set()
        self.clear_tries = 0
        self.waits = 0

    # ---------------------------------------------------------------- helpers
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
        if cell[1] < 5:
            return 4 * (self._dd(cell, door) + 6) + 5
        return 4 * max(11 - cell[1], 0) + 5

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

    # ---------------------------------------------------------------- main
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and res and not res.get("done"):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                self.skip.add((last[1], tuple(last[2:])))
            elif kind == "home":
                self.home_fail[tuple(last[1:])] = tick
            elif kind == "clear" and len(last) > 1:
                try:
                    self.clear_fail.add(tuple(last[1]))
                except Exception:
                    pass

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
        glass = obs.get("glass")
        people = obs.get("people") or {}
        alarm = obs.get("alarm")
        door = self._door_cells(obs)
        home_ok = home.get("cells_away") is not None or bool(glass and glass.get("home_over_glass"))
        home_t = home.get("ticks")
        if home_t is None:
            home_t = self._home_est(rcell, door) + (8 if glass else 0)

        if people.get("with_robot"):
            return self._home_cmd(obs, tick)

        limit = min(float(ticks_left), self._fire_time_left(obs))
        door_open = True
        shut_in = 10 ** 6
        effect_end = False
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
                effect_end = True
                limit = min(limit, shut_in)

        robot_far = rcell[1] < 5
        margin = 15 + 30.0 * bag_value / max(total, 1e-9)

        # danger with a load: bank now
        if bag and (not home_ok or health < 40):
            return self._home_cmd(obs, tick)
        if bag and effect_end and home_t + 12 >= shut_in:
            return self._home_cmd(obs, tick)
        if bag and robot_far and door_open and alarm and 4 * self._dd(rcell, door) + 15 >= shut_in:
            return self._home_cmd(obs, tick)

        slow_p = people.get("slow") or 1.0
        help_t = people.get("help_up_ticks") or 0
        dmg = (glass or {}).get("damage", 0) or 0

        # ---- sweep one doorway cell if crossing glass would cost a lot of health
        if glass and door_open and self.clear_tries < 2:
            gcells = set(tuple(c) for c in (glass.get("cells") or []))
            door_glass = [d for d in door if d in gcells]
            door_clean = any(d not in gcells for d in door)
            if door_glass and not door_clean:
                far_val = 0.0
                n_people_far = 0
                for r in obs.get("items") or []:
                    if r.get("where") == "floor" and tuple(r.get("cell", (0, 0)))[1] < 5:
                        far_val += r.get("value", 0) or 0
                        if r.get("kind") == "person":
                            n_people_far += 1
                crossings = 2 + 2 * n_people_far
                if robot_far:
                    crossings = max(crossings, 1)
                sweep_t = glass.get("sweep_ticks") or 20
                if far_val > 0 and dmg * crossings >= 30 and sweep_t <= 60 and \
                        shut_in > sweep_t + 60 and limit > sweep_t + 80:
                    cands = [d for d in door_glass if d not in self.clear_fail]
                    if cands:
                        d = min(cands, key=lambda c: self._cheb(rcell, c))
                        self.clear_tries += 1
                        return ("clear", (d[0], d[1]))

        best, best_score, best_is_person = None, -1.0, False
        feasible_person = None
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
                    if health - 2 * pieces * dmg > 45:
                        mode, t = ("glass",), 4 * og["cells_away"] + 10 + pieces * 2
            if mode is None:
                continue
            if is_person:
                t = t + help_t
            item_far = cell[1] < 5
            sp = slow_p if is_person else 1.0
            back = self._home_est(cell, door) * sp
            if item_far:
                if not door_open:
                    continue
                to_door = 4 * self._dd(cell, door) * sp
                if t + to_door + 10 >= shut_in:
                    continue
            elif robot_far:
                if not door_open or 4 * self._dd(rcell, door) + 10 >= shut_in:
                    continue
            if t + back + margin > limit:
                continue
            if is_person:
                if feasible_person is None or v > feasible_person[2]:
                    feasible_person = (k, mode, v, cell)
                if bag:
                    continue
                score = 3.0 * v / (t + back + 10.0)
                if r.get("burning"):
                    score *= 1.5
            else:
                score = v / (t + 15.0)
                if r.get("burning") or r.get("in_water"):
                    score *= 1.5
                if item_far and alarm and door_open:
                    score *= 1.3
            if score > best_score:
                best, best_score, best_is_person = (k, mode), score, is_person

        # with a load: bank early if waiting longer would lose a person to the door
        if bag and feasible_person is not None:
            pcell = feasible_person[3]
            trip = home_t + 4 * (self._dd(pcell, door) + 6) + help_t + 10
            if pcell[1] < 5 and alarm and door_open:
                trip += 4 * self._dd(pcell, door) * slow_p
                if trip + 50 >= shut_in and trip + 10 < shut_in:
                    return self._home_cmd(obs, tick)
            elif best is None or feasible_person[2] > 2 * bag_value:
                return self._home_cmd(obs, tick)

        if best is not None:
            k, mode = best
            self.waits = 0
            return ("get", k) + mode

        if bag:
            return self._home_cmd(obs, tick)

        # bag empty, nothing safe: cross fire for one worthwhile item
        if health >= 70 and share < end - 0.12 and ticks_left > 80:
            cand, cv = None, 0.0
            for r in obs.get("items") or []:
                if r.get("where") != "floor" or r.get("kind") == "person":
                    continue
                v = r.get("value", 0) or 0
                if v <= 0.5 or v < 0.06 * total:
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
                if est + 25 > limit:
                    continue
                if v > cv:
                    cand, cv = (k, mode), v
            if cand is not None:
                return ("get", cand[0]) + cand[1]
        return None
```