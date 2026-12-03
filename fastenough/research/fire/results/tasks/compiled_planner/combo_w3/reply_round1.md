The recorded games show four ways the planner lost value, and the program addresses each one:

- **Repeated failing commands.** The planner retried the same refused or no-route command dozens of times. The program remembers every failed command and blocks it for a while; after three failures a `get` is dropped for good.
- **Bags lost after picking up a person.** Rooms 102 and 105 kept trying to pick items with a person in tow, which is refused, or walked 150 ticks for nothing. Room 108 tried to help a person up with a full bag. Now a person is fetched only with an empty bag, and once the person is with the robot it goes straight home, using glass and then fire routes if it must.
- **Getting trapped behind the doorway.** Each trip through the doorway gets an estimate of when the robot will be back through it. That is checked against the known deadline once the alarm sounds. Before that, it is checked against the chance the door shuts first, using the uniform [earliest, latest] range shifted past the 30-tick warning. Trips with too high a chance, or one that would put the bag at risk, are refused. If the robot is beyond the doorway when the alarm sounds, it banks or crosses back at once.
- **Health spent on the doorway glass.** When there is value behind the wall, the program sweeps one doorway glass cell first, so later crossings cost no health.
- **Banking.** It keeps collecting while it is safe, then banks when any of these hold:
  - the burn share or the time cap is about to end the episode;
  - health is low;
  - the glass-free way home is gone;
  - the next item is a long detour for a big bag;
  - a person is waiting to be fetched.
- **Choosing targets.** Targets are ranked by value at pickup per extra tick. A burning item is valued at what it will be worth on arrival. Items behind the wall get a bonus while the door is open, and the person gets priority when the risk is low.

```python
import math


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.fail = {}
        self.fail_count = {}
        self.hist = []
        self.swept_try = set()
        self.waits = 0

    # ---------------------------------------------------------------- helpers
    def _key(self, cmd):
        out = []
        for x in cmd:
            if isinstance(x, (list, tuple)):
                out.append(tuple(x))
            else:
                out.append(x)
        return tuple(out)

    def _blocked(self, cmd, t, span=20, ban=True):
        k = self._key(cmd)
        if ban and self.fail_count.get(k, 0) >= 3:
            return True
        if k in self.fail and t - self.fail[k] < span:
            return True
        return False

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

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        t = obs.get("tick", 0) or 0
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done", True):
            k = self._key(last)
            self.fail[k] = t
            self.fail_count[k] = self.fail_count.get(k, 0) + 1

        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4) or 4
        pick_t = costs.get("pick_ticks", 10) or 10
        drop_t = costs.get("drop_ticks", 5) or 5
        item_loss = costs.get("item_loss_per_tick", 0.02) or 0.02

        robot = obs.get("robot") or {}
        r = robot.get("cell") or [0, 0]
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value", 1.0) or 1.0
        ticks_left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        grid = obs.get("grid") or {}
        safe_from = grid.get("safe_rows_from", 11) or 11

        alarm = obs.get("alarm") or {}
        glass = obs.get("glass") or {}
        people = obs.get("people") or {}

        glass_cells = set()
        for c in (glass.get("cells") or []):
            try:
                glass_cells.add((c[0], c[1]))
            except Exception:
                pass
        gdmg = glass.get("damage", 15) or 15

        door = alarm.get("door_cells") or []
        door = [list(d) for d in door if d is not None]
        if not door:
            door = [[c[0], c[1]] for c in glass_cells if c[1] == 5]
        if not door:
            door = [[7, 5], [8, 5]]
        pr = door[0][1]

        door_open = alarm.get("door_open", True) if alarm else True
        if door_open is None:
            door_open = True
        effect = alarm.get("effect", "shut") if alarm else "shut"
        alarm_on = bool(alarm.get("on")) if alarm else False
        earliest = alarm.get("earliest", 100) if alarm else 100
        latest = alarm.get("latest", 300) if alarm else 300
        warning = alarm.get("warning", 30) if alarm else 30
        if earliest is None:
            earliest = 100
        if latest is None:
            latest = 300
        if warning is None:
            warning = 30
        deadline = alarm.get("deadline") if alarm else None

        person_ids = set(people.get("ids") or [])
        slow_p = people.get("slow", 2) or 2
        help_t = people.get("help_up_ticks", 20) or 20
        p_loss = people.get("loss_per_tick_in_fire", 0.05) or 0.05
        with_person = bool(people.get("with_robot")) or any(b in person_ids for b in bag)
        cur_slow = slow_p if with_person else 1

        def far(c):
            return c[1] < pr

        rf = far(r)

        def to_door(c):
            return min(abs(c[0] - d[0]) + abs(c[1] - d[1]) for d in door) + 1

        def home_est(c, slow):
            if far(c):
                cells = to_door(c) + (safe_from - pr)
            else:
                cells = max(0, safe_from - c[1])
            return cells * tpc * slow * 1.2 + drop_t

        # burn rate and horizon
        self.hist.append((t, share))
        self.hist = [h for h in self.hist if t - h[0] <= 80]
        rate = 0.0
        for (t0, s0) in self.hist:
            if t - t0 >= 15:
                rate = max(rate, (share - s0) / float(t - t0))
                break
        rate = max(rate, 0.0012) * 1.2
        horizon = min(ticks_left, (end_share - share) / rate)
        if effect == "end" and alarm_on and deadline is not None:
            horizon = min(horizon, deadline - t)

        def risk(T):
            if not alarm:
                return 0.0
            if alarm.get("passed") or not door_open:
                return 1.0
            if alarm_on and deadline is not None:
                return 0.0 if T + 3 <= deadline else 1.0
            lo = max(earliest, t + warning)
            hi = latest
            if T <= lo:
                return 0.0
            if hi <= lo:
                return 1.0
            return min(1.0, (T - lo) / float(hi - lo))

        h = obs.get("home") or {}
        home_plain = h.get("ticks")
        hog = glass.get("home_over_glass")
        hog_pieces = None
        if hog is not None:
            if isinstance(hog, dict):
                hog_pieces = hog.get("pieces", 1) or 0
            else:
                hog_pieces = 1
        if home_plain is not None:
            home_now = home_plain
        else:
            home_now = home_est(r, cur_slow)

        def home_cmd():
            opts = []
            if home_plain is not None:
                opts.append(("home",))
            if hog_pieces is not None and health - gdmg * hog_pieces > 8:
                opts.append(("home", "glass"))
            opts.append(("home", True))
            opts.append(("home", True, "glass"))
            for o in opts:
                if not self._blocked(o, t, span=10, ban=False):
                    return o
            if robot.get("in_fire"):
                return opts[-1]
            return ("wait", 5)

        def escape_cmd():
            d = min(door, key=lambda d: abs(d[0] - r[0]) + abs(d[1] - r[1]))
            target = (d[0], pr + 1)
            for o in [("go", target), ("go", target, "glass"), ("go", target, True)]:
                if not self._blocked(o, t, span=10):
                    return o
            return None

        # 1. a person with the robot: straight home
        if with_person:
            return home_cmd()

        # 2. protect the bag
        if bag:
            if alarm_on and rf and (effect == "shut" or effect == "end"):
                return home_cmd()
            if horizon - home_now * 1.3 - 10 <= 0:
                return home_cmd()
            if home_plain is None and hog_pieces is None:
                return home_cmd()
            if home_plain is None and not rf and bag_value >= 2:
                return home_cmd()
            if hog_pieces is not None and home_plain is None and health - gdmg * hog_pieces < 25:
                return home_cmd()
            if health <= 30:
                return home_cmd()

        items = obs.get("items") or []
        floor = [i for i in items if i.get("where") == "floor" and (i.get("value") or 0) > 0.01]

        # 3. sweep one doorway glass cell when there is value behind the wall
        door_glass = [d for d in door if (d[0], d[1]) in glass_cells]
        far_value = sum((i.get("value") or 0) for i in floor if far(i.get("cell") or [0, 9]))
        if (door_open and not alarm_on and not rf and door_glass and len(door_glass) == len(door)
                and far_value >= 6 and horizon > 80):
            d = min(door_glass, key=lambda d: abs(d[0] - r[0]) + abs(d[1] - r[1]))
            if abs(d[0] - r[0]) + abs(d[1] - r[1]) <= 6:
                cmd = ("clear", (d[0], d[1]))
                k = self._key(cmd)
                if k not in self.swept_try:
                    self.swept_try.add(k)
                    return cmd
        door_swept = len(door_glass) < len(door)

        # 4. candidates
        best = None
        any_blocked = False
        person_pending = False
        for it in floor:
            iid = it.get("id")
            c = it.get("cell") or [0, 0]
            is_p = it.get("kind") == "person" or iid in person_ids
            v = it.get("value") or 0.0
            start = it.get("start") or v
            pk = help_t if is_p else pick_t
            modes = []
            if it.get("ticks_to_get") is not None:
                modes.append((("get", iid), it.get("ticks_to_get"), 0, False))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                modes.append((("get", iid, "glass"), og.get("cells_away") * tpc + pk + 2,
                               og.get("pieces", 1) or 0, False))
            if not modes:
                est = (abs(c[0] - r[0]) + abs(c[1] - r[1])) * tpc * 1.4 + pk
                modes.append((("get", iid, True, "glass"), est, 1, True))
            chosen = None
            for m in modes:
                if self._blocked(m[0], t):
                    any_blocked = True
                    continue
                chosen = m
                break
            if chosen is None:
                continue
            cmd, ticks, pieces, fire = chosen
            if fire and (health < 60 or v < 3):
                continue
            if is_p:
                if v >= 4:
                    person_pending = True
                if bag:
                    continue
            # health
            hp = health - gdmg * pieces - (25 if fire else 0)
            if (far(c) or rf) and not door_swept and (far(c) != rf or far(c)):
                hp -= gdmg
            if hp < 20:
                continue
            # value at pick
            if it.get("burning"):
                lr = (p_loss if is_p else item_loss) * start
                vp = v - lr * ticks
            else:
                vp = v
            if vp <= 0.05:
                continue
            slow_after = slow_p if is_p else 1
            hf = home_est(c, slow_after)
            if (ticks + hf) * 1.1 + 10 > horizon:
                continue
            # alarm risk
            P = 0.0
            if effect == "end":
                P = risk(t + ticks + hf)
            elif far(c) or rf:
                if not door_open:
                    continue
                if far(c):
                    Tc = t + ticks + to_door(c) * tpc * slow_after * 1.2 + 4
                else:
                    Tc = t + to_door(r) * tpc * 1.2 + 4
                P = risk(Tc)
            if P > 0.35:
                continue
            gain = vp * (1 - P) - P * bag_value
            if gain <= 0:
                continue
            if bag and not is_p:
                extra = max(ticks * 0.6, ticks + hf - home_now)
            else:
                extra = ticks + hf
            score = gain / max(extra, 8.0)
            if far(c) and effect == "shut" and not alarm_on and door_open:
                score *= 1.4
            if is_p and P <= 0.25:
                score *= 3.0
            if best is None or score > best[0]:
                best = (score, cmd, extra)

        if bag:
            if best is None:
                return home_cmd()
            if bag_value >= 0.35 * total and best[2] > 40:
                return home_cmd()
            if person_pending and best[2] > 25:
                return home_cmd()
            return best[1]

        if best is not None:
            self.waits = 0
            return best[1]

        if rf and (alarm_on or not door_open):
            e = escape_cmd()
            if e is not None:
                return e
        if any_blocked and self.waits < 8 and ticks_left > 20:
            self.waits += 1
            return ("wait", 5)
        return None
```