The recorded games point to six fixes:

- **Endless retries.** Most decisions were wasted repeating a command that had just failed (`"no route"` or `"refused"`, often 30 or more times). The program records failed commands and does not retry one for 20 ticks.
- **Items while carrying the person.** With the person in hand, every pick was refused, and Rooms 102, 104 and 105 lost 100 to 150 ticks this way. Once the person is up, the only command is home.
- **Person with a full bag.** Room 108 walked 52 ticks to the person with items in the bag and was refused. The person is fetched first, while the bag is still empty.
- **Trapped beyond the door.** Rooms 105 and 108 were caught on the far side when the door shut or the way home burned, and the bag was lost. The door cannot shut before `earliest`, or within `warning` ticks while the alarm is silent. A far-side job is taken only if it and the walk back through the door fit in that window.
- **Glass at the door.** Each crossing of the doorway glass cost 15 health. The program sweeps one door cell at the start (about 6 ticks), so every later trip there is free of glass.
- **Banking.** The program banks when the bag is large, the next item is far, health is low, time is short, the fire nears 50 % or the robot stands in fire. Otherwise it picks several nearby items per trip, preferring burning ones.

```python
"""Combo task (alarm + glass + people) policy."""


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
                    return ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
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

        alarm = obs.get("alarm")
        glass = obs.get("glass")
        people = obs.get("people")
        items = {it["id"]: it for it in obs["items"]}

        door_cells = []
        if alarm and alarm.get("door_cells"):
            door_cells = [tuple(c) for c in alarm["door_cells"]]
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

        glass_set = set()
        dmg = 15
        if glass:
            glass_set = set(tuple(c) for c in (glass.get("cells") or []))
            dmg = glass.get("damage") or 15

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
                # must cross the door on the way
                if back(rc) > window + slack:
                    return False
            n = need(c, slow)
            if n == 0:
                return True
            return t + n <= window + slack

        pids = set(people.get("ids") or []) if people else set()
        carrying_person = bool(people) and (bool(people.get("with_robot")) or any(b in pids for b in bag))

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
                return opts[-1]
            return ("wait", 5)

        def go_near():
            best, bd = None, None
            for c in grid.get("open") or []:
                c = tuple(c)
                if c[1] >= safe_from:
                    d = manh(c, rc)
                    if bd is None or d < bd:
                        best, bd = c, d
            if best is not None:
                cmd = ("go", best)
                if self.ok(cmd, tick):
                    return cmd
                cmd = ("go", best, "glass")
                if self.ok(cmd, tick):
                    return cmd
            return ("wait", 5)

        # 1. carrying a person: straight home
        if carrying_person:
            return go_home()

        # 2. emergencies with a load
        if bag:
            if far(rc) and window - need(rc) < 8:
                return go_home()
            if effect_end and need(rc) >= window - 8:
                return go_home()
            if health <= 35 or robot.get("in_fire"):
                return go_home()
            if home_t is not None and obs.get("ticks_left", 500) <= home_t + 20:
                return go_home()
            if (obs.get("burning_share") or 0) >= (obs.get("end_share") or 0.5) - 0.07:
                return go_home()
            if bagv >= 0.4 * total:
                return go_home()

        # 3. sweep one door cell early so far-side trips avoid glass
        if glass and door_cells and door_open and alarm and not alarm.get("on"):
            door_glassed = all(d in glass_set for d in door_cells)
            far_val = sum(it["value"] for it in obs["items"]
                          if it["where"] == "floor" and it["value"] > 0 and far(tuple(it["cell"])))
            if door_glassed and far_val > 3 and window > 40:
                for d in sorted(door_cells, key=lambda d: manh(d, rc)):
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
                cmd, t = None, None
                if rec.get("ticks_to_get") is not None:
                    cmd, t = ("get", pid), rec["ticks_to_get"]
                else:
                    og = rec.get("over_glass")
                    if og and og.get("pieces") is not None and og.get("cells_away") is not None \
                            and health - og["pieces"] * dmg >= 40:
                        cmd = ("get", pid, "glass")
                        t = 4 * og["cells_away"] + (people.get("help_up_ticks") or 20) + 2
                if cmd is None or not self.ok(cmd, tick):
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
                if bscore is None or score > bscore:
                    best, bscore, bt = cmd, score, t
                break

        if bag:
            if best is not None and home_t is not None and (bt <= 30 or (bt <= 45 and bagv < 10)):
                return best
            return go_home()
        if best is not None:
            return best

        # 6. nothing reachable the easy way: try one crossing through fire
        if health >= 60 and not far(rc):
            cand = [it for it in obs["items"]
                    if it["where"] == "floor" and it.get("kind") != "person" and it["id"] not in pids
                    and it["value"] >= 3 and not far(tuple(it["cell"]))]
            cand.sort(key=lambda it: -it["value"])
            for it in cand:
                cmd = ("get", it["id"], True)
                if self.ok(cmd, tick):
                    return cmd

        remaining = [it for it in obs["items"] if it["where"] == "floor" and it["value"] > 0.05]
        if not remaining:
            return None
        if far(rc) or robot.get("in_fire"):
            return go_near()
        return ("wait", 10)
```