The recorded games and last round's scores point to five changes:

- **0-tick loops.** Last round looped hundreds of times on `go` to the robot's own cell (rooms 111, 114, 115). It was standing in a burning safe-strip cell, so health drained, and it died in 114 and 115. Any command that finishes in 0 ticks is now treated as failed and not repeated. Escapes go to the nearest non-burning cell other than the robot's own.
- **Sweep the doorway early.** Last round never issued a `clear`. The doorway is now also found from the glass cells in the partition row, in case the alarm's door list does not match. Sweeping one doorway cell early lets later trips to the far side avoid glass. The planner also swept early.
- **Person first.** Getting the person first, over glass if needed, was the best opening for both the planner and the last program, so it stays.
- **Bolder with an empty bag.** Dying with an empty bag loses nothing already banked. So with an empty bag the program now tries fire routes, or fire plus glass, rather than waiting with items still on the floor.
- **Earlier retreat with a load.** With a load it heads home sooner on low health (≤ 40). If the route home crosses fire or glass it leaves even earlier (≤ 55), as in room 119.

```python
"""Combo task (alarm + glass + people) policy, round 2."""


def _key(c):
    if c is None:
        return None
    return tuple(tuple(x) if isinstance(x, (list, tuple)) else x for x in c)


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.fail = {}

    def ok(self, cmd, tick):
        t = self.fail.get(_key(cmd))
        return t is None or tick - t >= 20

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

    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if not res.get("done") or (res.get("ticks") == 0 and last[0] != "wait"):
                self.fail[_key(last)] = tick

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        health = obs["health"]
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value") or 0.0
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        total = obs.get("total_value") or 1.0
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        open_cells = [tuple(c) for c in (grid.get("open") or [])]

        alarm = obs.get("alarm")
        glass = obs.get("glass")
        people = obs.get("people")
        items = {it["id"]: it for it in obs["items"]}

        glass_set = set()
        dmg = 15
        if glass:
            glass_set = set(tuple(c) for c in (glass.get("cells") or []))
            dmg = glass.get("damage") or 15

        door_cells = []
        if alarm and alarm.get("door_cells"):
            try:
                door_cells = [tuple(c) for c in alarm["door_cells"]]
            except Exception:
                door_cells = []
        if not door_cells and glass_set:
            door_cells = [c for c in glass_set if c[1] == 5]
        door_row = door_cells[0][1] if door_cells else 5
        door_open = True if not alarm else bool(alarm.get("door_open", True))
        effect_end = bool(alarm) and alarm.get("effect") == "end"

        if not alarm:
            window = 10 ** 6
        elif not door_open:
            window = -1
        elif alarm.get("on"):
            window = (alarm.get("ticks_to_deadline") or 0) - 2
        else:
            window = max((alarm.get("earliest") or 100) - tick, alarm.get("warning") or 30)

        def far(c):
            return bool(alarm) and c[1] < door_row

        def manh(a, b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1])

        def back(c, slow=1.0):
            if not door_cells:
                return 0
            return 4 * slow * (min(manh(c, d) for d in door_cells) + 1)

        def home_est(c, slow=1.0):
            if far(c):
                return back(c, slow) + 4 * slow * max(0, safe_from - door_row - 1) + 5
            return 4 * slow * max(0, safe_from - c[1]) + 5

        def need(c, slow=1.0):
            if effect_end:
                return home_est(c, slow)
            return back(c, slow) if far(c) else 0

        def fits(t, c, slow=1.0, slack=0):
            if not alarm:
                return True
            if far(c) and not door_open:
                return False
            if far(rc) and not far(c) and window < 10 ** 5:
                if back(rc) > window + slack:
                    return False
            n = need(c, slow)
            if n == 0:
                return True
            return t + n <= window + slack

        pids = set(people.get("ids") or []) if people else set()
        carrying_person = bool(people) and (bool(people.get("with_robot")) or any(b in pids for b in bag))

        def escape():
            # move to the nearest non-burning cell (not the current one), prefer safe strip
            best, bd = None, None
            prefer_safe = not far(rc) or door_open
            for c in open_cells:
                if c == rc or c in burning or c in glass_set:
                    continue
                if far(c) and not far(rc):
                    continue
                d = manh(c, rc)
                if prefer_safe and c[1] < safe_from:
                    d += 6
                if bd is None or d < bd:
                    best, bd = c, d
            if best is not None:
                for cmd in (("go", best), ("go", best, True), ("go", best, True, "glass")):
                    if self.ok(cmd, tick):
                        return cmd
            return ("wait", 3)

        def go_home():
            opts = []
            if home_t is not None:
                opts.append(("home",))
            if glass:
                if health > dmg + 10:
                    opts.append(("home", "glass"))
                opts.append(("home", True, "glass"))
            else:
                opts.append(("home", True))
            for c in opts:
                if self.ok(c, tick):
                    return c
            if robot.get("in_fire"):
                return escape()
            return ("wait", 3)

        # 1. carrying a person: straight home
        if carrying_person:
            return go_home()

        # 2. emergencies with a load
        if bag:
            if robot.get("in_safe"):
                if self.ok(("drop",), tick):
                    return ("drop",)
            if far(rc) and window - need(rc) < 8:
                return go_home()
            if effect_end and need(rc) >= window - 8:
                return go_home()
            if health <= 40 or robot.get("in_fire"):
                return go_home()
            if home_t is None and health <= 55:
                return go_home()
            if home_t is not None and obs.get("ticks_left", 500) <= home_t + 20:
                return go_home()
            if (obs.get("burning_share") or 0) >= (obs.get("end_share") or 0.5) - 0.07:
                return go_home()
            if bagv >= 0.4 * total:
                return go_home()

        # standing in fire with an empty bag: step out
        if not bag and robot.get("in_fire"):
            return escape()

        # 3. sweep one door cell early so far-side trips avoid glass
        if glass and door_cells and door_open and alarm and not alarm.get("on") and not far(rc):
            door_blocked = all(d in glass_set for d in door_cells)
            far_val = sum(it["value"] for it in obs["items"]
                          if it["where"] == "floor" and it["value"] > 0 and far(tuple(it["cell"])))
            if door_blocked and far_val > 3 and window > 40:
                for d in sorted(door_cells, key=lambda d: manh(d, rc)):
                    if d in burning:
                        continue
                    cmd = ("clear", d)
                    if self.ok(cmd, tick):
                        return cmd

        # 4. the person, only with an empty bag
        if people and not bag:
            pslow = people.get("slow") or 2
            ploss = people.get("loss_per_tick_in_fire") or 0.05
            for pid in sorted(pids):
                rec = items.get(pid)
                if not rec or rec["where"] != "floor" or rec["value"] < 3:
                    continue
                c = tuple(rec["cell"])
                cands = []
                if rec.get("ticks_to_get") is not None:
                    cands.append((("get", pid), rec["ticks_to_get"]))
                og = rec.get("over_glass")
                if og and og.get("pieces") is not None and og.get("cells_away") is not None \
                        and health - og["pieces"] * dmg >= 40:
                    cands.append((("get", pid, "glass"),
                                  4 * og["cells_away"] + (people.get("help_up_ticks") or 20) + 2))
                for cmd, t in cands:
                    if not self.ok(cmd, tick):
                        continue
                    varr = rec["value"]
                    if rec.get("burning"):
                        varr -= ploss * rec.get("start", rec["value"]) * t
                    if varr < 3:
                        continue
                    if not fits(t, c, pslow, slack=15):
                        continue
                    return cmd

        # 5. items
        best, bscore, bt = None, None, None
        for it in obs["items"]:
            if it["where"] != "floor" or it.get("kind") == "person" or it["id"] in pids:
                continue
            if it["value"] <= 0.05:
                continue
            c = tuple(it["cell"])
            opts = []
            if it.get("ticks_to_get") is not None:
                opts.append((("get", it["id"]), it["ticks_to_get"]))
            og = it.get("over_glass")
            if glass and og and og.get("pieces") is not None and og.get("cells_away") is not None:
                if og["pieces"] <= 2 and health - og["pieces"] * dmg >= 45:
                    opts.append((("get", it["id"], "glass"), 4 * og["cells_away"] + 12 + 8 * og["pieces"]))
            for cmd, t in opts:
                if not self.ok(cmd, tick):
                    continue
                if not fits(t, c):
                    continue
                varr = it["value"]
                if it.get("burning"):
                    varr -= 0.02 * it.get("start", it["value"]) * t
                if varr <= 0.05:
                    continue
                ret = 4 * max(0, safe_from - c[1])
                score = varr / (t + 0.5 * ret + 5.0)
                if it.get("burning"):
                    score *= 1.3
                if len(cmd) == 3:
                    score *= 0.8
                if bscore is None or score > bscore:
                    best, bscore, bt = cmd, score, t
                break

        if bag:
            if best is not None and home_t is not None and (bt <= 30 or (bt <= 45 and bagv < 10)):
                return best
            return go_home()
        if best is not None:
            return best

        # 6. empty bag, nothing reachable the easy way: try through fire (nothing banked is at risk)
        if health >= 40:
            cand = [it for it in obs["items"]
                    if it["where"] == "floor" and it["id"] not in pids
                    and it.get("kind") != "person" and it["value"] >= 1.5
                    and fits(30, tuple(it["cell"]))]
            cand.sort(key=lambda it: (-it["value"], manh(tuple(it["cell"]), rc)))
            for it in cand:
                cmds = [("get", it["id"], True)]
                if glass and health >= 60:
                    cmds.append(("get", it["id"], True, "glass"))
                for cmd in cmds:
                    if self.ok(cmd, tick):
                        return cmd

        remaining = [it for it in obs["items"] if it["where"] == "floor" and it["value"] > 0.05]
        if not remaining:
            return None
        if far(rc) and not door_open:
            return ("wait", 10)
        if far(rc):
            return go_home() if bag else escape()
        return ("wait", 10)
```