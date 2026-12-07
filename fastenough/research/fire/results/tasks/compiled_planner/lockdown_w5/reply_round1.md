The recorded games show five ways the planner lost value or time, and this program fixes each one:

1. **Repeated failed commands.** In rooms 105 and 108 it repeated a failed "get through fire" dozens of times. Every failed (item, mode) pair is now remembered and never tried again.
2. **Bags lost to fire crossings.** It died while carrying a bag after crossing fire (rooms 103, 106, 109). Fire is now crossed only with an empty bag, good health, and when no fire-free option is left.
3. **Batching is kept.** The planner's habit of collecting many items and banking once is kept. Each pick must leave time to get home before the projected end, using the measured burn rate and the tick cap.
4. **The doorway alarm.** Before the alarm sounds, the door cannot shut before max(`earliest`, now + `warning`), so every far-side pick must leave time to get back through the door by then. Once the alarm sounds, the known deadline is used. If the alarm ends the episode, the program banks before the deadline.
5. **Waiting instead of stopping.** Items blocked only by the unknown alarm time are waited for, with an empty bag and out of fire. When nothing reachable is left, the program stops instead of standing in the strip.
6. **Glass in the doorway.** The program sweeps one doorway cell once, so later trips, including carrying a person, do not cost health. If sweeping is not possible, it walks over glass while health allows.
7. **People.** A person is rescued first, with an empty bag, while the door is open. If the bag is full and the person can still be reached, the program banks first.

```python
"""Program for the lockdown tasks (alarm / glass / people / combo), works on all API versions.

Collect several items per trip (best projected value per tick), bank before the episode can end,
never get trapped beyond the doorway: every far-side pick must leave time to get back through the
door before the earliest tick it could shut. Rescue people first, sweep a doorway glass cell once,
cross fire only with an empty bag, never retry a failed command.
"""

import math


def _t(c):
    return (int(c[0]), int(c[1]))


def _man(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


BIG = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()          # (id, mode tuple) that failed
        self.hist = []             # (tick, burning share)
        self.home_stage = 0
        self.clear_tried = set()
        self.errors = 0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            self.errors += 1
            if self.errors > 30:
                return None
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ---------------------------------------------------------------- helpers
    def _home_cmd(self, obs):
        glass = obs.get("glass")
        h = obs.get("home") or {}
        seq = [("home",)]
        if glass:
            seq.append(("home", "glass"))
        seq.append(("home", True))
        if glass:
            seq.append(("home", True, "glass"))
        stage = self.home_stage
        if h.get("ticks") is None and stage == 0:
            stage = 1
        if stage >= len(seq):
            return None
        return seq[stage]

    def _decide(self, obs):
        t = int(obs.get("tick") or 0)
        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((t, share))

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            kind = last[0]
            if not res.get("done"):
                if kind == "get" and len(last) > 1:
                    self.skip.add((last[1], tuple(last[2:])))
                elif kind == "home":
                    self.home_stage += 1
                elif kind == "clear" and len(last) > 1:
                    try:
                        self.clear_tried.add(_t(last[1]))
                    except Exception:
                        pass
            elif kind == "home":
                self.home_stage = 0

        robot = obs.get("robot") or {}
        r = _t(robot.get("cell") or (0, 0))
        bag = obs.get("bag") or []
        if not bag:
            self.home_stage = 0
        health = float(obs.get("health") or 0)
        costs = obs.get("costs") or self.rules.get("costs") or {}
        loss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        grid = obs.get("grid") or {}
        safe = int(grid.get("safe_rows_from", 11) or 11)
        opened = [_t(c) for c in (grid.get("open") or [])]
        burning = set(_t(c) for c in (grid.get("burning") or []))

        people = obs.get("people")
        if people and people.get("with_robot"):
            return self._home_cmd(obs)

        # ---- doorway
        alarm = obs.get("alarm")
        door = []
        if alarm and alarm.get("door_cells"):
            door = [_t(c) for c in alarm["door_cells"]]
        part = door[0][1] if door else 5
        if not door:
            door = [c for c in opened if c[1] == part]

        def far(c):
            return c[1] < part

        def exit_ticks(c):
            if not far(c) or not door:
                return 0
            return 4 * (min(_man(c, d) for d in door) + 1)

        def home_est(c):
            if c[1] >= safe:
                return 5
            if not far(c) or not door:
                return 4 * (safe - c[1]) + 5
            return 4 * min(_man(c, d) + (safe - d[1]) for d in door) + 5

        # ---- deadlines
        L = BIG
        end_at_L = False
        door_open = True
        alarm_pending = False
        if alarm:
            door_open = bool(alarm.get("door_open", True)) and not alarm.get("passed")
            end_at_L = alarm.get("effect") == "end"
            if door_open:
                if alarm.get("on") and alarm.get("deadline") is not None:
                    L = int(alarm["deadline"])
                else:
                    alarm_pending = True
                    L = max(int(alarm.get("earliest") or 0), t + int(alarm.get("warning") or 0) + 1)

        end_share = float(obs.get("end_share") or 0.5)
        t0, s0 = self.hist[0]
        for (tk, sh) in self.hist:
            if tk <= t - 30:
                t0, s0 = tk, sh
        rate = (share - s0) / (t - t0) if t > t0 else 0.0
        rate = max(rate * 1.3, 0.0008)
        burn_left = max(0.0, (end_share - share) / rate)
        ticks_left = int(obs.get("ticks_left") or 0)
        T_end = t + min(ticks_left - 3, burn_left - 6)

        glass = obs.get("glass")
        gdmg = float(glass.get("damage") or 0) if glass else 0.0
        sweep = int(glass.get("sweep_ticks") or 10) if glass else 0
        glass_cells = set(_t(c) for c in (glass.get("cells") or [])) if glass else set()
        swept = set(_t(c) for c in (glass.get("swept") or [])) if glass else set()
        door_glass = [d for d in door if d in glass_cells and d not in swept]

        h = obs.get("home") or {}
        home_now = h.get("ticks")
        if home_now is None:
            home_now = home_est(r)

        # ---- escape: beyond the door with the door about to shut
        if far(r) and door_open and alarm and t + exit_ticks(r) + 8 >= L:
            if bag:
                return self._home_cmd(obs)
            if door:
                d = min(door, key=lambda x: _man(r, x))
                return ("go", (d[0], part + 1))
        # ---- bag at risk of the episode ending
        if bag and t + home_now + 6 >= min(T_end, L if end_at_L else BIG):
            return self._home_cmd(obs)

        items = obs.get("items") or []

        def options(it, allow_fire):
            opts = []
            if it.get("ticks_to_get") is not None:
                opts.append(((), float(it["ticks_to_get"]), 0.0))
            og = it.get("over_glass")
            if glass and og and og.get("cells_away") is not None:
                pieces = float(og.get("pieces") or 0)
                opts.append((("glass",), 4.0 * og["cells_away"] + 10, pieces * gdmg))
            if not opts and allow_fire:
                c = _t(it["cell"])
                mode = (True, "glass") if glass else (True,)
                opts.append((mode, 4.0 * _man(r, c) * 1.3 + 10, 30.0))
            return [o for o in opts if (it["id"], o[0]) not in self.skip]

        def feasible(c, ticks, slow=1.0, extra=0.0):
            """returns (ok, blocked_only_by_unknown_alarm)"""
            tt = t + ticks + extra
            margin = 6 + 0.1 * ticks
            ok_door = True
            if alarm and door_open and (far(c) or far(r)):
                ok_door = tt + exit_ticks(c) * slow + margin <= L
            if alarm and not door_open and far(c) != far(r):
                return False, False
            hc = home_est(c) * slow
            ok_end = tt + hc + margin <= T_end
            if end_at_L:
                ok_door = ok_door and tt + hc + margin <= L
            if ok_end and not ok_door:
                return False, alarm_pending
            return ok_end and ok_door, False

        def plan(it, opts, slow=1.0, extra=0.0):
            """best (score, command) for one record, with door sweeping; None if not feasible"""
            c = _t(it["cell"])
            best = None
            blocked = False
            for mode, ticks, hcost in opts:
                v = float(it.get("value") or 0)
                start = float(it.get("start") or v)
                if it.get("burning"):
                    v -= start * loss * ticks
                if v <= 0.05:
                    continue
                cmd = ("get", it["id"]) + tuple(mode)
                if "glass" in mode and door_glass and far(c) and not far(r) and True not in mode:
                    d = min(door_glass, key=lambda x: _man(r, x))
                    if d not in self.clear_tried:
                        ok, bl = feasible(c, ticks + sweep, slow, extra)
                        if ok:
                            cmd = ("clear", d)
                            hcost = 0.0
                if health - hcost < 40:
                    continue
                ok, bl = feasible(c, ticks, slow, extra)
                blocked = blocked or bl
                if not ok:
                    continue
                score = v / (ticks + extra + 12)
                if alarm and door_open and far(c):
                    score *= 1.25
                if True in mode:
                    score *= 0.5
                if best is None or score > best[0]:
                    best = (score, cmd)
            return best, blocked

        # ---- people first
        if people:
            slow = float(people.get("slow") or 1.0)
            hu = float(people.get("help_up_ticks") or 0)
            pids = set(people.get("ids") or [])
            for it in items:
                if it.get("id") in pids and it.get("where") == "floor":
                    best, _ = plan(it, options(it, False), slow, hu)
                    if best is not None:
                        if not bag:
                            if best[1][0] == "clear":
                                self.clear_tried.add(best[1][1])
                            return best[1]
                        if not far(r):
                            return self._home_cmd(obs)

        # ---- items
        best = None
        blocked_any = False
        for it in items:
            if it.get("where") != "floor" or it.get("kind", "item") == "person":
                continue
            if float(it.get("value") or 0) <= 0.05:
                continue
            allow_fire = (not bag) and health >= 60 and float(it.get("value") or 0) >= 1.0
            b, bl = plan(it, options(it, allow_fire))
            blocked_any = blocked_any or bl
            if b is not None and (best is None or b[0] > best[0]):
                best = b
        if best is not None:
            if best[1][0] == "clear":
                self.clear_tried.add(best[1][1])
            return best[1]

        if bag:
            return self._home_cmd(obs)
        if blocked_any:
            if r in burning or robot.get("in_fire"):
                cells = [c for c in opened if c not in burning and not far(c)]
                if cells:
                    return ("go", min(cells, key=lambda x: _man(r, x)))
            return ("wait", 10)
        return None
```