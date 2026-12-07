The recorded games show seven fixable losses, and the program below addresses each one:

1. **Repeating failed commands.** Planners retried the same failing "get" up to 50 times and hit the 60-decision cap with the bag unbanked (rooms 105, 106, 108, 109). Every failed command is now remembered and not retried.
2. **Fetching items with a person in tow.** "get" is refused while carrying a person, which wasted 90 to 150 ticks (rooms 102, 104). With a person, the robot now always goes straight home.
3. **Trying to help a person up with a full bag.** This was refused, the robot sat on the far side, and the door shut (room 108, score 0). The robot now banks first, and only then fetches the person, who gets priority with an empty bag.
4. **Far-side trips that run past the door shutting.** A trip to the far side (rows 0 to 4) is weighed against the chance the doorway shuts before the robot is back through it. That chance comes from the deadline range, or from the known deadline once the alarm sounds. The expected loss includes the bag already carried.
5. **Wasted time at the end.** Room 100 spent its end sweeping glass and waiting. The program stops when nothing is left to fetch.
6. **Glass on the doorway.** At the start, if valuable items lie across the partition, it sweeps one glass doorway cell once, which saves 15 health on each crossing.
7. **Bag lost to time or fire.** Burning items are valued at what they will be worth on arrival. It banks before time, health, burning share or the decision count run out.

```python
"""Combo program (alarm + glass + people): greedy fetcher with door-shut risk, person handling and failure memory."""


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4) or 4
        self.pick = costs.get("pick_ticks", 10) or 10
        self.drop = costs.get("drop_ticks", 5) or 5
        self.iloss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.failed = {}      # command key -> tick of failure
        self.n = 0
        self.swept_door = False
        self.hist = []

    # ---------- helpers ----------
    @staticmethod
    def _key(cmd):
        return tuple(tuple(c) if isinstance(c, list) else c for c in cmd)

    def _is_failed(self, cmd, tick):
        k = self._key(cmd)
        if k not in self.failed:
            return False
        if cmd[0] == "home":
            return tick - self.failed[k] <= 3
        return True

    def _home_cmd(self, obs, health, dmg):
        tick = obs.get("tick", 0) or 0
        h = obs.get("home") or {}
        g = obs.get("glass") or {}
        hog = g.get("home_over_glass")
        pieces = 1
        if isinstance(hog, dict) and hog.get("pieces") is not None:
            pieces = hog.get("pieces") or 0
        opts = []
        if h.get("ticks") is not None:
            opts.append(("home",))
        if health > pieces * dmg:
            opts.append(("home", "glass"))
        if health > 20:
            opts.append(("home", True))
            if health > pieces * dmg + 10:
                opts.append(("home", True, "glass"))
        for c in opts:
            if not self._is_failed(c, tick):
                return c
        return None

    def _p_shut(self, al, tick, finish):
        if not al:
            return 0.0
        if al.get("passed") or not al.get("door_open", True):
            return 1.0
        if al.get("on") and al.get("deadline") is not None:
            return 1.0 if finish >= al["deadline"] - 3 else 0.0
        warning = al.get("warning") or 30
        lo = max(al.get("earliest") or 100, tick + warning + 1)
        hi = al.get("latest") or 300
        if finish <= lo:
            return 0.0
        if hi <= lo:
            return 1.0
        return min(1.0, (finish - lo) / float(hi - lo))

    # ---------- main ----------
    def decide(self, obs):
        self.n += 1
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", "glass")
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.failed[self._key(last)] = tick

        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0
        ticks_left = obs.get("ticks_left", 500 - tick)
        share = obs.get("burning_share", 0) or 0
        end_share = obs.get("end_share", 0.5) or 0.5
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (9, 7))
        tpc = self.tpc

        # burn rate -> rough ticks until the half-burnt end
        self.hist.append((tick, share))
        t0, s0 = self.hist[0]
        for (tt, ss) in self.hist:
            if tt >= tick - 60:
                t0, s0 = tt, ss
                break
        rate = (share - s0) / float(tick - t0) if tick > t0 else 0.0
        ticks_to_end = (end_share - share) / rate if rate > 1e-6 else 1e9

        people = obs.get("people") or {}
        pids = set(people.get("ids") or [])
        pslow = people.get("slow") or 2
        help_t = people.get("help_up_ticks") or 20
        ploss = people.get("loss_per_tick_in_fire") or 0.05
        carrying_person = bool(people.get("with_robot")) or any(b in pids for b in bag)

        g = obs.get("glass") or {}
        dmg = g.get("damage") or 15
        glass_cells = set(tuple(c) for c in (g.get("cells") or []))

        al = obs.get("alarm")
        door_cells = []
        if al:
            door_cells = [tuple(c) for c in (al.get("door_cells") or [])]
        if not door_cells:
            door_cells = [(7, 5), (8, 5)]
        door_row = door_cells[0][1]
        door_open = (al.get("door_open", True) if al else True)
        effect = (al.get("effect") if al else None) or "shut"
        door_glass = all(d in glass_cells for d in door_cells)

        def is_far(c):
            return c[1] < door_row

        def door_dist(c):
            return min(abs(c[0] - d[0]) + abs(c[1] - d[1]) for d in door_cells)

        def home_from(c, slow=1):
            if is_far(c):
                cells = door_dist(c) + max(0, 11 - door_row)
            else:
                cells = max(0, 11 - c[1])
            return cells * tpc * slow + self.drop

        h = obs.get("home") or {}
        home_t = h.get("ticks")
        if home_t is None:
            home_t = home_from(rc, pslow if carrying_person else 1) + 8

        robot_far = is_far(rc)

        # 1. a person with us: straight home
        if carrying_person:
            return self._home_cmd(obs, health, dmg)

        # 2. trapped beyond a shut door: nothing can be banked any more
        if robot_far and not door_open:
            return None

        # 3. alarm emergencies
        if al and al.get("on") and door_open and al.get("ticks_to_deadline") is not None:
            ttd = al["ticks_to_deadline"]
            if effect == "end":
                if bag and ttd <= home_t + 10:
                    return self._home_cmd(obs, health, dmg)
            elif robot_far:
                exit_t = (door_dist(rc) + 1) * tpc + 4
                if ttd <= exit_t + 10:
                    if bag:
                        c = self._home_cmd(obs, health, dmg)
                        if c is not None:
                            return c
                    tgt = min(door_cells, key=lambda d: abs(d[0] - rc[0]) + abs(d[1] - rc[1]))
                    for c in [("go", (tgt[0], door_row + 1)), ("go", (tgt[0], door_row + 1), "glass")]:
                        if not self._is_failed(c, tick):
                            return c

        # 4. bank before limits run out
        if bag:
            if (self.n >= 50 or ticks_left <= home_t + 15
                    or share >= end_share - 0.05 or ticks_to_end <= home_t * 1.3 + 10):
                c = self._home_cmd(obs, health, dmg)
                if c is not None:
                    return c
        if self.n >= 58:
            return self._home_cmd(obs, health, dmg) if bag else None

        items = [it for it in (obs.get("items") or []) if it.get("where") == "floor"]

        # 5. one sweep of the doorway glass early on, if the far side is worth it
        if (not self.swept_door and al and door_open and door_glass and not bag
                and tick < 60 and not robot_far and door_dist(rc) <= 4):
            far_val = sum((it.get("value") or 0) for it in items
                          if is_far(tuple(it.get("cell") or (0, 0))) and not it.get("burning"))
            if far_val >= 8:
                self.swept_door = True
                tgt = min(door_cells, key=lambda d: abs(d[0] - rc[0]) + abs(d[1] - rc[1]))
                c = ("clear", tgt)
                if not self._is_failed(c, tick):
                    return c

        # 6. candidates
        cands = []
        for it in items:
            v = it.get("value") or 0
            if v <= 0:
                continue
            k = it.get("id")
            c = tuple(it.get("cell") or (0, 0))
            start = it.get("start") or v
            is_p = (k in pids) or it.get("kind") == "person"
            if not is_far(c) and not robot_far:
                pass
            elif not door_open and is_far(c) != robot_far:
                continue
            gt = help_t if is_p else self.pick
            opts = []
            if it.get("cells_away") is not None and it.get("ticks_to_get") is not None:
                opts.append((("get", k), it["ticks_to_get"], 0))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                opts.append((("get", k, "glass"), og["cells_away"] * tpc + gt, og.get("pieces") or 1))
            if not opts and health >= 70 and v >= 5:
                d = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                opts.append((("get", k, True, "glass"), int(d * tpc * 1.5) + gt, 1))
            slow_after = pslow if is_p else 1
            for cmd, t, pieces in opts:
                if self._is_failed(cmd, tick):
                    continue
                cross_back = 1 if (is_far(c) and door_glass) else 0
                if health <= (pieces + cross_back) * dmg + 10:
                    continue
                v_arr = v
                if it.get("burning"):
                    lr = (ploss if is_p else self.iloss) * start
                    v_arr = v - lr * t
                if v_arr <= 0.05:
                    continue
                hf = home_from(c, slow_after)
                if t + hf + 5 > ticks_left:
                    continue
                if t + hf > 0.85 * ticks_to_end:
                    continue
                # door / deadline risk
                p = 0.0
                if al:
                    if effect == "end":
                        p = self._p_shut(al, tick, tick + t + hf)
                    elif is_far(c):
                        exit_t = (door_dist(c) + 1) * tpc * slow_after + 4
                        p = self._p_shut(al, tick, tick + t + exit_t)
                    elif robot_far:
                        p = self._p_shut(al, tick, tick + t)
                if p > 0.3:
                    continue
                exp = (1 - p) * v_arr - p * (0 if is_p else bag_value)
                if exp <= 0:
                    continue
                score = exp / (t + 0.5 * hf + 1.0)
                cands.append((score, is_p, cmd, c, exp, p))
                break

        if not cands:
            if bag:
                return self._home_cmd(obs, health, dmg)
            return None

        persons = [x for x in cands if x[1] and x[5] <= 0.25 and x[4] >= 4]
        if persons:
            if not bag:
                return max(persons, key=lambda x: x[0])[2]
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c

        things = [x for x in cands if not x[1]]
        if not things:
            if bag:
                return self._home_cmd(obs, health, dmg)
            return max(cands, key=lambda x: x[0])[2]
        best = max(things, key=lambda x: x[0])

        # bank first when the next trip crosses the door and home is close
        if bag and bag_value >= 5 and is_far(best[3]) and not robot_far and home_t <= 30:
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c
        # bank a big bag once the fire is large
        if bag and bag_value >= 10 and share >= 0.25:
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c
        return best[2]
```