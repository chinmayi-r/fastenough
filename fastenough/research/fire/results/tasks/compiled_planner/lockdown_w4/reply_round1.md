The recorded games show four ways the planner lost value, and the program changes one thing for each:

- **What worked:** filling the bag with several items before banking. The reflex banks after every pick; this program keeps the planner's habit, but before each pick it checks that the walk home still fits in the time left.
- **Deaths and lost bags (rooms 103, 106, 109):** they came from walking through fire with a loaded bag, or from staying far out after a fire crossing. This program crosses fire only with an empty bag, with health of at least 70 and while under 40 % of the floor burns. After such a crossing it goes straight home.
- **Repeated failed commands (rooms 105, 108):** the planner re-issued the same "no route" command dozens of times. This program remembers failed commands, does not retry them for 30 ticks, and stops after repeated zero-tick failures.
- **Waiting after everything was banked (rooms 100, 102, 104, 107):** this wasted decisions, and in room 107 the robot lost health standing in fire. This program stops instead.
- **Alarm:** a far-side item is fetched only if the robot can get back through the doorway before the deadline. Before the alarm sounds, the program assumes the earliest possible deadline: the later of `earliest` and now plus the `warning`. Far-side items get a priority boost while the door is open, and the robot leaves the far side early. With effect "end", every trip must bank before the deadline.
- **Glass:** if items are only reachable over glass, the program uses the glass route when health allows. It sweeps one doorway cell once, so later crossings cost no health.
- **People:** a reachable person is fetched first, with the bag emptied first and the slower walk back counted. Carrying a person always means going straight home.

```python
"""Lockdown program: alarm (+ glass, people); multi-item trips with deadline-aware feasibility."""

DOOR_ROW = 5


def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = {}
        self.glass_skip = {}
        self.fire_skip = set()
        self.home_tried = set()
        self.cleared = False
        self.must_home = False
        self.t0 = None
        self.s0 = None
        self.zero_fail = 0
        self.waits = 0

    def decide(self, obs):
        try:
            res = obs.get("last_result")
            if res is not None and not res.get("done") and (res.get("ticks") or 0) == 0:
                self.zero_fail += 1
            else:
                self.zero_fail = 0
            if self.zero_fail >= 8:
                return None
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.zero_fail < 3:
                    return ("home",)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs.get("tick", 0)
        tl = obs.get("ticks_left", 500)
        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick = costs.get("pick_ticks", 10)
        dropt = costs.get("drop_ticks", 5)
        loss = costs.get("item_loss_per_tick", 0.02)
        health = obs.get("health", 100)
        robot = obs.get("robot") or {}
        rc = robot.get("cell") or [0, 0]
        bag = obs.get("bag") or []
        grid = obs.get("grid") or {}
        safe_from = grid.get("safe_rows_from", 11)
        open_cells = grid.get("open") or []
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        glass = obs.get("glass")
        last, res = obs.get("last_command"), obs.get("last_result")

        # ---- learn from the last command
        if last and res is not None:
            kind = last[0]
            if not res.get("done"):
                if kind == "get" and len(last) > 1:
                    k = last[1]
                    extra = list(last[2:])
                    if any(x is True for x in extra):
                        self.fire_skip.add(k)
                    elif "glass" in extra:
                        self.glass_skip[k] = tick
                    else:
                        self.skip[k] = tick
                elif kind == "home":
                    self.home_tried.add(tuple(last))
                elif kind == "clear":
                    self.cleared = True
            else:
                if kind == "home":
                    self.home_tried = set()
                    self.must_home = False
                elif kind == "get" and any(x is True for x in list(last[2:])):
                    if bag:
                        self.must_home = True
        if not bag:
            self.must_home = False

        # ---- fire growth estimate
        share = obs.get("burning_share", 0) or 0
        end_share = obs.get("end_share", 0.5) or 0.5
        if self.t0 is None and share > 0:
            self.t0, self.s0 = tick, share
        fire_left = 10 ** 6
        if self.t0 is not None and tick > self.t0 and share > self.s0:
            rate = (share - self.s0) / float(tick - self.t0)
            if rate > 0:
                fire_left = (end_share - share) / rate * 0.8
        hard = min(tl, fire_left)

        # ---- alarm / door
        alarm = obs.get("alarm")
        door_cells = []
        door_open = True
        T_door = None
        if alarm:
            door_cells = [list(c) for c in (alarm.get("door_cells") or [])]
            door_open = bool(alarm.get("door_open", True)) and not alarm.get("passed")
            effect_end = alarm.get("effect") == "end"
            if door_open:
                if alarm.get("on") and alarm.get("ticks_to_deadline") is not None:
                    T_door = alarm["ticks_to_deadline"]
                else:
                    e = alarm.get("earliest") or 0
                    w = alarm.get("warning") or 0
                    T_door = max(e, tick + w) - tick
                if effect_end:
                    hard = min(hard, T_door)
        if not door_cells:
            door_cells = [list(c) for c in open_cells if c[1] == DOOR_ROW]
        door_row = door_cells[0][1] if door_cells else DOOR_ROW

        def is_far(c):
            return c[1] < door_row

        def to_door(c):
            if not door_cells:
                return 0
            return (min(_cheb(c, d) for d in door_cells) + 1) * tpc

        def home_est(c):
            if is_far(c) and door_cells:
                return to_door(c) + max(0, safe_from - door_row - 1) * tpc + dropt
            return max(0, safe_from - c[1]) * tpc + dropt

        def door_ok(c, t_get, slow=1.0):
            if T_door is None or not door_cells:
                return True
            m = 10
            if is_far(c):
                return t_get + to_door(c) * slow + m <= T_door
            if is_far(rc):
                return t_get + m <= T_door
            return True

        def go_home():
            if home_t is not None:
                return ("home",)
            variants = [("home",)]
            if glass:
                variants.append(("home", "glass"))
            variants.append(("home", True))
            if glass:
                variants.append(("home", True, "glass"))
            for v in variants:
                if v not in self.home_tried:
                    return v
            return None

        # trapped beyond a shut door: nothing more can be banked
        if alarm and not door_open and is_far(rc):
            return None

        # ---- people
        people = obs.get("people") or {}
        person_ids = set(people.get("ids") or [])
        pslow = people.get("slow") or 1.0
        help_t = people.get("help_up_ticks") or 0
        carrying_person = bool(people.get("with_robot")) or any(b in person_ids for b in bag)
        if carrying_person or (bag and self.must_home):
            return go_home()

        if bag and home_t is None:
            return go_home()

        # ---- candidates
        items = obs.get("items") or []
        cands = []
        person_cands = []
        for it in items:
            if it.get("where") != "floor":
                continue
            k = it.get("id")
            val = it.get("value") or 0
            if val <= 0.05:
                continue
            c = it.get("cell") or [0, 0]
            is_person = it.get("kind") == "person" or k in person_ids
            mode = None
            tget = None
            pen = 0.0
            if it.get("ticks_to_get") is not None and tick - self.skip.get(k, -999) >= 30:
                tget = it["ticks_to_get"]
                mode = "plain"
            else:
                og = it.get("over_glass")
                if og and glass and og.get("cells_away") is not None and tick - self.glass_skip.get(k, -999) >= 30:
                    dmg = (glass.get("damage") or 0) * (og.get("pieces") or 1)
                    if health - dmg >= 40:
                        tget = og["cells_away"] * tpc + pick
                        pen = dmg * 0.5
                        mode = "glass"
            if tget is None:
                continue
            s = pslow if is_person else 1.0
            if is_person:
                tget += help_t
            back = home_est(c) * s
            if tget + back + 15 > hard:
                continue
            if not door_ok(c, tget, s):
                continue
            arrive = val
            if it.get("burning"):
                arrive = val - loss * (it.get("start") or val) * tget
            if arrive <= 0.05:
                continue
            ref = home_t if home_t is not None else home_est(rc)
            detour = max(0, back - ref)
            score = arrive / (tget + 0.5 * detour + pen + 5.0)
            if T_door is not None and is_far(c):
                score *= 1.5
            if it.get("burning"):
                score *= 1.3
            entry = (score, -tget, k, mode, c)
            if is_person:
                person_cands.append(entry)
            else:
                cands.append(entry)

        def cmd_for(e):
            if e[3] == "glass":
                return ("get", e[2], "glass")
            return ("get", e[2])

        if person_cands:
            if bag:
                h = go_home()
                if h is not None:
                    return h
            else:
                return cmd_for(max(person_cands))

        # ---- sweep one doorway cell once if far items need glass
        if glass and not self.cleared and door_open and not is_far(rc) and not bag:
            need = any(it.get("where") == "floor" and is_far(it.get("cell") or [0, 9])
                       and it.get("ticks_to_get") is None and it.get("over_glass")
                       and (it.get("value") or 0) >= 1 for it in items)
            sw = glass.get("sweep_ticks") or 0
            gcells = [list(c) for c in (glass.get("cells") or []) if c[1] == door_row]
            if need and gcells and sw <= 40 and (glass.get("damage") or 0) >= 4 \
                    and (T_door is None or T_door > 80) and hard > 120:
                self.cleared = True
                g = min(gcells, key=lambda d: _cheb(d, rc))
                return ("clear", (g[0], g[1]))

        if cands:
            return cmd_for(max(cands))

        # ---- nothing worth a fire-free trip
        if bag:
            return go_home()

        # leave the far side before the door shuts
        if T_door is not None and is_far(rc) and door_cells:
            if (alarm and alarm.get("on")) or T_door < to_door(rc) + 30:
                near = [c for c in open_cells if c[1] == door_row + 1]
                if near:
                    tgt = min(near, key=lambda c: _cheb(c, rc))
                    return ("go", (tgt[0], tgt[1]))

        # through fire with an empty bag only
        if health >= 70 and share < 0.4:
            best = None
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it.get("id")
                if k in self.fire_skip or k in person_ids or it.get("kind") == "person":
                    continue
                val = it.get("value") or 0
                if val < 2:
                    continue
                c = it.get("cell") or [0, 0]
                if alarm and not door_open and is_far(c) != is_far(rc):
                    continue
                t = _cheb(rc, c) * tpc * 1.3 + pick
                if t + home_est(c) + 40 > hard:
                    continue
                if not door_ok(c, t):
                    continue
                sc = val / (t + 5.0)
                if best is None or sc > best[0]:
                    best = (sc, k, c)
            if best is not None:
                k, c = best[1], best[2]
                if glass and is_far(c) != is_far(rc):
                    return ("get", k, True, "glass")
                return ("get", k, True)

        # items briefly blocked may reopen: wait a little, out of fire
        recent = any(it.get("where") == "floor" and (it.get("value") or 0) > 0.5
                     and tick - self.skip.get(it.get("id"), -999) < 30 for it in items)
        if recent and not robot.get("in_fire") and self.waits < 6 and tl > 60:
            self.waits += 1
            return ("wait", 10)
        return None
```