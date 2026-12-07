The recorded games show these failures:
- **Death with a full bag (room 119).** The robot went fetching on low health after crossing fire, then died on the walk home.
- **Doorway glass never swept.** The doorway glass costs 15 health on every crossing, so the person trip alone costs 30. The old sweep rule required every door cell to be glass, so it never fired. Sweeping one door cell takes about 10 ticks and makes the whole far half free of glass.
- **The planner's own traces** waste many decisions repeating refused commands, such as picking while carrying a person.

What this program does differently:
- **Sweeps once early.** If the far half is worth at least 8, it sweeps the nearest glassy door cell first. Once the sweep succeeds, it stops counting door glass on crossings.
- **Health floor.** No plan may leave health below 25 after glass steps. Routes through fire need health of at least 60.
- **Low health.** Below 40, it only fetches near-side items with a fire-free route and at least 3 cells from fire. Below 30 with a bag, it banks at once.
- **Kept from before:** fetch the person first, then collect items in batches. It still weighs the risk of the door shutting and remembers commands that failed.

```python
"""Combo program (alarm + glass + people): person first, door glass swept once, batched fetching,
door-shut risk, health floor and fire-proximity guard when weak."""


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4) or 4
        self.pick = costs.get("pick_ticks", 10) or 10
        self.drop = costs.get("drop_ticks", 5) or 5
        self.iloss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.failed = {}
        self.n = 0
        self.sweep_tried = False
        self.door_swept = False
        self.hist = []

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
        if last is not None and res is not None:
            if not res.get("done"):
                self.failed[self._key(last)] = tick
            elif last[0] == "clear":
                self.door_swept = True

        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0
        ticks_left = obs.get("ticks_left", 500 - tick)
        share = obs.get("burning_share", 0) or 0
        end_share = obs.get("end_share", 0.5) or 0.5
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (9, 7))
        tpc = self.tpc

        grid = obs.get("grid") or {}
        burning = set(tuple(c) for c in (grid.get("burning") or []))

        def fire_dist(c):
            if not burning:
                return 99
            return min(max(abs(c[0] - b[0]), abs(c[1] - b[1])) for b in burning)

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
        door_glass_cells = [d for d in door_cells if d in glass_cells]
        if not door_glass_cells:
            door_glass_cells = [c for c in glass_cells if c[1] == door_row]
        door_glass = (not self.door_swept) and bool(door_glass_cells)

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

        # 2. trapped beyond a shut door
        if robot_far and not door_open:
            if bag:
                c = self._home_cmd(obs, health, dmg)
                if c is not None:
                    return c
            return None

        # 2b. weak with a load: bank now
        if bag and health < 30:
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c

        # 3. alarm emergencies
        if al and al.get("on") and door_open and al.get("ticks_to_deadline") is not None:
            ttd = al["ticks_to_deadline"]
            if effect == "end":
                if bag and ttd <= home_t + 10:
                    c = self._home_cmd(obs, health, dmg)
                    if c is not None:
                        return c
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

        # 5. sweep one doorway glass cell early if the far half is worth crossing for
        if (not self.sweep_tried and door_glass and door_open and not bag and not robot_far
                and tick < 80 and not (al and al.get("on")) and door_dist(rc) <= 6):
            far_val = sum((it.get("value") or 0) for it in items
                          if is_far(tuple(it.get("cell") or (0, 0))) and not it.get("burning"))
            if far_val >= 8:
                self.sweep_tried = True
                tgt = min(door_glass_cells, key=lambda d: abs(d[0] - rc[0]) + abs(d[1] - rc[1]))
                c = ("clear", (tgt[0], tgt[1]))
                if not self._is_failed(c, tick) and fire_dist(tgt) >= 2:
                    return c

        weak = health < 40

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
            if not door_open and is_far(c) != robot_far:
                continue
            if weak and (is_far(c) or fire_dist(c) < 3):
                continue
            gt = help_t if is_p else self.pick
            opts = []
            if it.get("cells_away") is not None and it.get("ticks_to_get") is not None:
                opts.append((("get", k), it["ticks_to_get"], 0, False))
            og = it.get("over_glass")
            if not weak and isinstance(og, dict) and og.get("cells_away") is not None:
                opts.append((("get", k, "glass"), og["cells_away"] * tpc + gt, og.get("pieces") or 1, False))
            if not opts and health >= 70 and v >= 5:
                d = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                opts.append((("get", k, True, "glass"), int(d * tpc * 1.5) + gt, 1, True))
            slow_after = pslow if is_p else 1
            for cmd, t, pieces, thru_fire in opts:
                if self._is_failed(cmd, tick):
                    continue
                cross_back = 1 if (is_far(c) and door_glass and pieces > 0) else 0
                if health - (pieces + cross_back) * dmg < 25:
                    continue
                if thru_fire and health < 60:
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

        if bag and bag_value >= 5 and is_far(best[3]) and not robot_far and home_t <= 30:
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c
        if bag and bag_value >= 10 and share >= 0.25:
            c = self._home_cmd(obs, health, dmg)
            if c is not None:
                return c
        return best[2]
```