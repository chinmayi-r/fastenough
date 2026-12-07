Lessons from the recorded games, and what this program changes:

1. **Collect, then bank.** The planner's best rooms (101, 102, 104, 107, 108) fill the bag and bank once. This program does the same. It banks early only when banking is nearly on the way, when the bag is large and the fire threatens the route home, or when no further fetch fits the deadlines.
2. **Failed commands repeated.** Rooms 105 and 108 burned dozens of decisions repeating a failed "no route" command. Every failed command is now put on hold for 30 ticks.
3. **Bags lost after crossing fire (103, 106).** Fire crossing is allowed only with an empty bag, and only when the estimated health cost there and back, from a fire-weighted search, leaves a margin.
4. **Lockdown (the alarm).** Before the alarm rings, the deadline is at least max(earliest, now + warning). A fetch on the far side is taken only if the robot can be back across the doorway by then. With the "end" effect, it must be able to bank by then instead. When the alarm rings while the robot is on the far side, it leaves at once.
5. **End by burning share.** A recent burn-rate estimate predicts when half the floor will burn. No fetch is started if its return would come after that.
6. **Standing in fire (107).** After banking, the robot moves off burning cells instead of waiting in place. It waits only a limited number of times, then stops.
7. **Glass and people.** Glass is crossed with the "glass" command form only while health allows. A person is fetched only with an empty bag and taken home at once; the slower walk home is counted.
8. **Choosing what to fetch.** Items are ranked by value per tick. Items near fire, already burning, or on the far side before the lockdown get a bonus.

```python
"""Program for the fire / lockdown (alarm) family of tasks. Deterministic, standard library only."""

import heapq
import math
from collections import deque

NEI4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = 10 ** 9


def _bfs(sources, passable):
    dist = {}
    dq = deque()
    for s in sources:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        for di, dj in NEI4:
            n = (c[0] + di, c[1] + dj)
            if n not in dist and n in passable:
                dist[n] = d
                dq.append(n)
    return dist


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.hold = {}          # command key -> tick until which it is not retried
        self.share_hist = []
        self.waits = 0

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _key(cmd):
        return tuple(str(x) for x in cmd)

    def _held(self, cmd, tick):
        return self.hold.get(self._key(cmd), -1) > tick

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return ("wait", 10)

    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4) or 4
        pick_t = costs.get("pick_ticks", 10) or 10
        drop_t = costs.get("drop_ticks", 5) or 5
        loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        health = obs.get("health", 100) or 0
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell", (0, 0)))
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value") or 0.0
        total = obs.get("total_value") or 1.0
        grid = obs.get("grid") or {}
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in grid.get("open", []))
        open_set.add(rc)
        burning = set(tuple(c) for c in grid.get("burning", []))
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5

        # ---- record failures of the previous command
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and res and not res.get("done"):
            self.hold[self._key(last)] = tick + 30

        # ---- optional task parts
        glass = obs.get("glass")
        glass_cells = set()
        damage = 0
        if glass:
            glass_cells = set(tuple(c) for c in (glass.get("cells") or []))
            damage = glass.get("damage", 10) or 0
        use_glass = bool(glass) and health > damage * 4 + 30

        flood = obs.get("flood")
        wf = 1.3 if flood else 1.0
        wind = obs.get("wind")
        fire_speed = 15.0 if wind else 25.0

        people = obs.get("people")
        p_slow = 1.0
        help_t = pick_t
        if people:
            p_slow = people.get("slow", 1.5) or 1.5
            help_t = people.get("help_up_ticks", pick_t) or pick_t

        # ---- partition row and doorway
        prow = 5
        al = obs.get("alarm")
        door_cells = []
        if al and al.get("door_cells"):
            door_cells = [tuple(c) for c in al["door_cells"]]
            prow = door_cells[0][1]
        else:
            door_cells = [c for c in open_set if c[1] == prow]

        # ---- alarm deadline (lower bound before the alarm rings)
        alarm_active = False
        dl = INF
        effect = "shut"
        if al and not al.get("passed") and al.get("door_open", True):
            alarm_active = True
            effect = al.get("effect", "shut") or "shut"
            if al.get("on") and al.get("deadline") is not None:
                dl = al["deadline"]
            else:
                dl = max(al.get("earliest", 0) or 0, tick + (al.get("warning", 60) or 60))

        # ---- time horizon from burning share
        self.share_hist.append((tick, share))
        ref = self.share_hist[0]
        for h in self.share_hist:
            if h[0] <= tick - 40:
                ref = h
        slope = 0.0012
        if tick - ref[0] >= 10 and share > ref[1]:
            slope = max(slope * 0.5, (share - ref[1]) / float(tick - ref[0]))
        tte = (end_share - share) / max(slope, 1e-4)
        horizon = min(ticks_left, tte * 0.9) - 8

        # ---- maps
        passable = set(c for c in open_set if c not in burning and (use_glass or c not in glass_cells))
        strip = [c for c in passable if c[1] >= safe_from]
        H = _bfs(strip, passable)
        R = _bfs([rc], passable)
        F = _bfs(list(burning), open_set) if burning else {}
        N = _bfs([c for c in passable if c[1] > prow], passable)
        hr_cache = {}

        def Hr(r):
            if r not in hr_cache:
                pr = set(c for c in passable if F.get(c, 99) > r)
                hr_cache[r] = _bfs([c for c in pr if c[1] >= safe_from], pr)
            return hr_cache[r]

        def spot_of(cell, dmap):
            best = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (cell[0] + di, cell[1] + dj)
                    if c in dmap:
                        k = (dmap[c], H.get(c, 999))
                        if best is None or k < best[0]:
                            best = (k, c)
            return best[1] if best else None

        def home_cmds():
            hm = obs.get("home") or {}
            opts = []
            if hm.get("ticks") is not None:
                opts.append(("home",))
            if glass and use_glass:
                opts.append(("home", "glass"))
            opts.append(("home", True))
            if glass and use_glass:
                opts.append(("home", True, "glass"))
            for o in opts:
                if not self._held(o, tick):
                    return o
            return opts[-1]

        far = lambda c: c[1] < prow
        items = obs.get("items") or []
        with_person = bool(people and people.get("with_robot"))

        # ---- carrying a person: go home now
        if with_person:
            return home_cmds()

        # ---- alarm on, robot on the far side: candidates must fit, else leave (handled below)
        # ---- build fire-free candidates
        cands = []
        for it in items:
            if it.get("where") != "floor":
                continue
            val = it.get("value", 0) or 0
            if val <= 0.05:
                continue
            is_person = it.get("kind") == "person"
            if is_person and bag:
                continue_ok = False
            else:
                continue_ok = True
            cell = tuple(it["cell"])
            tget = it.get("ticks_to_get")
            glass_word = False
            if tget is None and glass and use_glass and it.get("over_glass"):
                og = it["over_glass"]
                if og.get("cells_away") is not None:
                    pieces = og.get("pieces", 1) or 0
                    if health - pieces * damage * 2 > 30:
                        tget = og["cells_away"] * tpc + pick_t
                        glass_word = True
            if tget is None:
                continue
            if is_person:
                tget += max(0, help_t - pick_t)
            spot = spot_of(cell, R) or cell
            hs = H.get(spot)
            if hs is None:
                hs = min([H[n] + 1 for n in ((cell[0] + a, cell[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)) if n in H] or [None]) if any(
                    (cell[0] + a, cell[1] + b) in H for a in (-1, 0, 1) for b in (-1, 0, 1)) else None
            if hs is None:
                continue
            slow = p_slow if is_person else 1.0
            ret = tpc * hs * wf * slow + drop_t
            t_end = tick + tget
            if t_end + ret > tick + horizon:
                continue
            if alarm_active:
                if effect == "end":
                    if t_end + ret + 3 > dl:
                        continue
                elif far(spot) or far(cell):
                    nd = N.get(spot)
                    if nd is None:
                        continue
                    if t_end + tpc * nd * wf * slow + 4 > dl:
                        continue
            v_pick = val
            if it.get("burning"):
                v_pick = val - loss * (it.get("start", val) or val) * tget
            if v_pick <= 0.05:
                continue
            urg = 0.0
            fd = F.get(cell, 99)
            if it.get("burning"):
                urg = 1.0
            elif fd <= 2:
                urg = 0.8
            elif fd <= 5:
                urg = 0.3
            if alarm_active and far(cell):
                urg += 0.5
            score = v_pick * (1.0 + urg) / (tget + 10.0)
            r = min(4, int(math.ceil((tget + ret) / fire_speed)))
            hrm = Hr(r)
            risky = not any((spot[0] + a, spot[1] + b) in hrm for a in (-1, 0, 1) for b in (-1, 0, 1))
            cmd = ["get", it["id"]]
            if glass_word:
                cmd.append("glass")
            cmd = tuple(cmd)
            if self._held(cmd, tick):
                continue
            cands.append((score, it, cmd, spot, tget, risky, is_person, continue_ok))

        cands.sort(key=lambda x: -x[0])

        if cands:
            score, it, cmd, spot, tget, risky, is_person, ok = cands[0]
            if bag:
                home_reach = H.get(rc) is not None or (obs.get("home") or {}).get("ticks") is not None
                if is_person and home_reach:
                    return home_cmds()
                if risky and bag_value >= 0.25 * total and home_reach:
                    return home_cmds()
                # bank first if it is almost on the way
                if H.get(rc) is not None and H.get(spot) is not None:
                    detour = tpc * (H[rc] + H[spot]) * wf + drop_t - (tget - pick_t)
                    if detour <= 12:
                        return home_cmds()
                if is_person:
                    # cannot pick a person with a bag; take next non-person
                    for c in cands[1:]:
                        if not c[6]:
                            return c[2]
                    return home_cmds()
            self.waits = 0
            return cmd

        # ---- nothing fire-free fits
        if bag:
            return home_cmds()

        # alarm on and robot on the far side with empty bag: get out
        if alarm_active and effect != "end" and far(rc) and door_cells:
            best = None
            for d in door_cells:
                t = (d[0], d[1] + 1)
                if t in R and (best is None or R[t] < R[best]):
                    best = t
            if best is not None:
                cmd = ("go", best, "glass") if (glass and use_glass) else ("go", best)
                if not self._held(cmd, tick):
                    return cmd

        # ---- empty bag: consider walking through fire
        def fire_map(sources):
            best = {}
            hp = []
            for s in sources:
                heapq.heappush(hp, (1 if s in burning else 0, 0, s))
            ok_cells = set(c for c in open_set if use_glass or c not in glass_cells)
            ok_cells.add(rc)
            while hp:
                f, d, c = heapq.heappop(hp)
                if c in best:
                    continue
                best[c] = (f, d)
                for di, dj in NEI4:
                    n = (c[0] + di, c[1] + dj)
                    if n in ok_cells and n not in best:
                        heapq.heappush(hp, (f + (1 if n in burning else 0), d + 1, n))
            return best

        if health > 30:
            FR = fire_map([rc])
            FH = fire_map([c for c in open_set if c[1] >= safe_from])
            fbest = None
            for it in items:
                if it.get("where") != "floor" or (it.get("value", 0) or 0) <= 0.3:
                    continue
                cell = tuple(it["cell"])
                spot, sk = None, None
                for a in (-1, 0, 1):
                    for b in (-1, 0, 1):
                        c = (cell[0] + a, cell[1] + b)
                        if c in FR and (sk is None or FR[c] < sk):
                            sk, spot = FR[c], c
                if spot is None or spot not in FH:
                    continue
                f_to, d_to = FR[spot]
                f_back, d_back = FH[spot]
                need = 12 * (f_to + f_back) + 15
                if health < need:
                    continue
                is_person = it.get("kind") == "person"
                slow = p_slow if is_person else 1.0
                t_total = tpc * d_to * wf + (help_t if is_person else pick_t) + tpc * d_back * wf * slow + drop_t
                if t_total > horizon:
                    continue
                if alarm_active:
                    if effect == "end" and tick + t_total + 3 > dl:
                        continue
                    if effect != "end" and far(cell) and tick + t_total > dl:
                        continue
                val = it.get("value", 0) or 0
                if it.get("burning"):
                    val -= loss * (it.get("start", val) or val) * tpc * d_to
                if val <= 0.3:
                    continue
                cmd = ["get", it["id"], True]
                if glass and use_glass:
                    cmd.append("glass")
                cmd = tuple(cmd)
                if self._held(cmd, tick):
                    continue
                sc = val / (t_total + 20.0 * (f_to + f_back))
                if fbest is None or sc > fbest[0]:
                    fbest = (sc, cmd)
            if fbest is not None:
                self.waits = 0
                return fbest[1]

        # ---- standing in fire: step out to the nearest non-burning cell (prefer the strip)
        if rc in burning or robot.get("in_fire"):
            best = None
            for c, d in R.items():
                if c == rc or c in burning:
                    continue
                k = (0 if c[1] >= safe_from else 1, d)
                if best is None or k < best[0]:
                    best = (k, c)
            if best is not None:
                return ("go", best[1])

        # ---- anything still worth waiting for?
        left = [it for it in items if it.get("where") == "floor" and (it.get("value", 0) or 0) > 0.3]
        if left and self.waits < 12 and ticks_left > 30:
            self.waits += 1
            return ("wait", 10)
        return None
```