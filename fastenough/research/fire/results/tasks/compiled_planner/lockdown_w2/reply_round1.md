The recorded games show four ways the planner lost value, and what this program does about each:

- **What worked, kept:** the planner fills the bag over many picks and banks once. It also fetches far-half and threatened items first, so the program does the same instead of banking after every pick.
- **Bags lost to fire (rooms 103, 106, 109):** the planner crossed fire with too little health left. Here, fire crossings happen only with an empty bag. The program first estimates the health cost of the round trip through the burning cells and crosses only if it can survive both ways.
- **Repeated failed commands (rooms 105, 108):** dozens of identical "no route, 0 ticks" commands. Every failed command is remembered, and home attempts move on to the next fallback.
- **Lockdown (alarm):** while the alarm is silent, the door is assumed to shut at the earliest possible tick. A far-half item is fetched only if the robot can get back across the doorway before then. With effect "end", the whole bag must be banked before the deadline.
- **Fire ending the episode:** the program tracks how fast the burning share grows, estimates when it will reach half the floor, and accepts a pick only if it can still get home with a safety margin. It goes home when the next item is worth less than the risk to the bag, and banks early when the strip is on the way.
- **Glass, people, extinguisher:** routes over glass are used when the damage fits the health budget. A person is fetched with an empty bag and walked home at the slower pace. If the way home is cut off, the extinguisher sprays the fire on the shortest route home.
- **Waiting:** with an empty bag the robot waits (out of the fire) instead of stopping while value is left on the floor.

```python
"""Fire / lockdown program, version 4.

Collects several items per trip (as the planner does), but every pick must leave a margin to get
home before the predicted end (fire share, tick cap, alarm deadline) and, for items beyond the
partition, to cross the doorway before it may shut. Fire is crossed only with an empty bag and a
health budget for the way there and back. Failed commands are remembered so nothing loops.
"""
import heapq


def _t(c):
    return (int(c[0]), int(c[1]))


def _key(cmd):
    out = []
    for x in cmd:
        if isinstance(x, (list, tuple)):
            out.append(tuple(x))
        else:
            out.append(x)
    return tuple(out)


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        costs = self.rules.get("costs") or {}
        self.tpc = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.skip = set()
        self.skip_fire = set()
        self.failed = set()
        self.hist = []
        self.last_tick = None
        self.same = 0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            tick = int(obs.get("tick", 0) or 0)
        except Exception:
            tick = 0
        if tick == self.last_tick:
            self.same += 1
        else:
            self.same = 0
        self.last_tick = tick
        if self.same > 15:
            try:
                if (obs.get("ticks_left") or 0) > 1:
                    return ("wait", 1)
            except Exception:
                pass
            return None
        try:
            return self._decide(obs, tick)
        except Exception:
            try:
                if obs.get("bag") and (("home",), tick) not in self.failed:
                    self.failed.add((("home",), tick))
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------ helpers
    def _search(self, sources, open_, burning, allow_fire):
        dist, par, h = {}, {}, []
        for s in sources:
            if s not in open_:
                continue
            b = s in burning
            if b and not allow_fire:
                continue
            d = (1 if b else 0, 0)
            if s not in dist or d < dist[s]:
                dist[s] = d
                par[s] = None
                heapq.heappush(h, (d[0], d[1], s))
        while h:
            f, st, u = heapq.heappop(h)
            if dist.get(u) != (f, st):
                continue
            i, j = u
            for v in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if v not in open_:
                    continue
                b = v in burning
                if b and not allow_fire:
                    continue
                nd = (f + (1 if b else 0), st + 1)
                od = dist.get(v)
                if od is None or nd < od:
                    dist[v] = nd
                    par[v] = u
                    heapq.heappush(h, (nd[0], nd[1], v))
        return dist, par

    @staticmethod
    def _best(dmap, cells):
        best = None
        for c in cells:
            d = dmap.get(c)
            if d is not None and (best is None or d < best):
                best = d
        return best

    def _ok(self, cmd, tick):
        return (_key(cmd), tick) not in self.failed

    def _spray_cmd(self, obs, open_, burning, safe_all, rob, tick):
        ext = obs.get("extinguisher")
        if not isinstance(ext, dict):
            return None
        if not (ext.get("charges") or 0) > 0:
            return None
        if not (ext.get("held") or ext.get("cells_away") is not None):
            return None
        dist, par = self._search(safe_all, open_, burning, True)
        if rob not in dist or dist[rob][0] < 2:
            return None
        u = par.get(rob)
        while u is not None:
            if u in burning:
                cmd = ("spray", (u[0], u[1]))
                return cmd if self._ok(cmd, tick) else None
            u = par.get(u)
        return None

    def _home(self, obs, tick, h_now, glass_on, open_, burning, safe_all, rob):
        opts = []
        if h_now is not None:
            opts.append(("home",))
        if glass_on:
            opts.append(("home", "glass"))
        sp = self._spray_cmd(obs, open_, burning, safe_all, rob, tick)
        if sp is not None:
            opts.append(sp)
        opts.append(("home", True))
        if glass_on:
            opts.append(("home", True, "glass"))
        for o in opts:
            if self._ok(o, tick):
                return o
        return ("wait", 5)

    # ------------------------------------------------------------------ main
    def _decide(self, obs, tick):
        # record failures
        last = obs.get("last_command")
        res = obs.get("last_result") or {}
        if last is not None and res and not res.get("done", True):
            self.failed.add((_key(last), tick))
            if last[0] == "get" and len(last) > 1:
                if True in list(last[2:]):
                    self.skip_fire.add(last[1])
                self.skip.add(last[1])

        g = obs.get("grid") or {}
        open_ = set(_t(c) for c in (g.get("open") or []))
        burning = set(_t(c) for c in (g.get("burning") or []))
        safe_from = int(g.get("safe_rows_from", 11) or 11)

        alarm = obs.get("alarm") if isinstance(obs.get("alarm"), dict) else None
        door, door_open = set(), True
        if alarm:
            door = set(_t(c) for c in (alarm.get("door_cells") or []))
            door_open = bool(alarm.get("door_open", True))
        if not door_open:
            open_ -= door
        part = min(c[1] for c in door) if door else 5

        robot = obs.get("robot") or {}
        rob = _t(robot.get("cell", (0, 0)))
        health = float(obs.get("health", 100) or 0)

        gl = obs.get("glass") if isinstance(obs.get("glass"), dict) else None
        glass_on = gl is not None
        dmg = float(gl.get("damage", 0) or 0) if gl else 0.0

        flood = obs.get("flood")
        ffac = 1.3 if flood else 1.0

        people = obs.get("people") if isinstance(obs.get("people"), dict) else None
        pslow = float(people.get("slow", 2) or 2) if people else 1.0
        phelp = float(people.get("help_up_ticks", 0) or 0) if people else 0.0

        bag = obs.get("bag") or []
        bag_val = float(obs.get("bag_value") or 0)

        safe_all = [c for c in open_ if c[1] >= safe_from]
        dh, _ = self._search(safe_all, open_, burning, False)
        near_src = [c for c in open_ if c[1] > part]
        dn = None
        if alarm and door_open:
            dn, _ = self._search(near_src, open_, burning, False)

        # ---- timing
        ticks_left = float(obs.get("ticks_left", 500 - tick) or 0)
        t_cap = tick + ticks_left
        share = float(obs.get("burning_share") or 0)
        end_share = float(obs.get("end_share") or 0.5)
        self.hist.append((tick, share))
        t0, s0 = 0, 0.0
        for tt, ss in self.hist:
            if tt <= tick - 40:
                t0, s0 = tt, ss
        rate = max(0.0, (share - s0) / (tick - t0)) if tick > t0 else 0.0
        rem = max(0.0, end_share - share)
        t_fire = tick + rem / max(1.5 * rate, 0.0012)
        t_fire_r = tick + rem / max(rate, 0.0008)

        D, effect_end = None, False
        if alarm and door_open and not alarm.get("passed"):
            effect_end = alarm.get("effect") == "end"
            if alarm.get("on") and alarm.get("deadline") is not None:
                D = float(alarm.get("deadline"))
            else:
                D = max(float(alarm.get("earliest") or 0),
                        tick + float(alarm.get("warning") or 0) + 1)
        T_end = min(t_cap, t_fire)
        T_rel = min(t_cap, t_fire_r)
        if effect_end and D is not None:
            T_end = min(T_end, D)
            if alarm.get("on") and alarm.get("deadline") is not None:
                T_rel = min(T_rel, D)
            elif alarm.get("latest") is not None:
                T_rel = min(T_rel, float(alarm.get("latest")))

        hm = obs.get("home") or {}
        h_now = hm.get("ticks")
        if h_now is None:
            d = self._best(dh, [rob])
            if d is None:
                d0 = self._best(dh, [(rob[0] + 1, rob[1]), (rob[0] - 1, rob[1]),
                                     (rob[0], rob[1] + 1), (rob[0], rob[1] - 1)])
                if d0 is not None and obs.get("robot", {}).get("in_fire"):
                    d = (0, d0[1] + 1)
            # only trust our own estimate for planning, not for the plain "home" command
            h_plan = d[1] * self.tpc * ffac + self.drop_t if d is not None else None
        else:
            h_plan = float(h_now)

        def home_now_cmd():
            return self._home(obs, tick, h_now, glass_on, open_, burning, safe_all, rob)

        # ---- carrying a person: straight home
        if people and people.get("with_robot"):
            return home_now_cmd()

        # ---- low health with a load
        if bag and health < 35:
            return home_now_cmd()

        items = obs.get("items") or []

        def reach(cell):
            out = []
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    c = (cell[0] + a, cell[1] + b)
                    if c in open_:
                        out.append(c)
            return out

        def fire_dist(cell):
            if not burning:
                return 99
            return min(max(abs(cell[0] - b[0]), abs(cell[1] - b[1])) for b in burning)

        def candidates(relax):
            out = []
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it.get("id")
                if k in self.skip:
                    continue
                v = float(it.get("value") or 0)
                if v <= 0:
                    continue
                person = it.get("kind") == "person"
                if person and bag:
                    pass  # considered, but a bank comes first
                cell = _t(it["cell"])
                c = it.get("ticks_to_get")
                cmd = ("get", k)
                gcost = 0.0
                if c is None:
                    og = it.get("over_glass")
                    if glass_on and isinstance(og, dict) and og.get("cells_away") is not None:
                        c = float(og["cells_away"]) * self.tpc + self.pick_t
                        gcost = float(og.get("pieces", 0) or 0) * dmg
                        cmd = ("get", k, "glass")
                    else:
                        continue
                c = float(c)
                if person and phelp > self.pick_t:
                    c += phelp - self.pick_t
                if not self._ok(cmd, tick):
                    continue
                if gcost > 0 and gcost * 2 + 15 >= health:
                    continue
                rc = reach(cell)
                hs = self._best(dh, rc)
                if hs is None:
                    continue
                slow = pslow if person else 1.0
                h = hs[1] * self.tpc * ffac * slow + self.drop_t
                start = float(it.get("start") or v)
                lr = 0.0
                if it.get("burning"):
                    lr += self.iloss * start
                if it.get("in_water") and flood:
                    lr += float(flood.get("item_loss_per_tick", 0) or 0) * start
                if person and it.get("burning") and people:
                    lr = float(people.get("loss_per_tick_in_fire", 0) or 0) * start
                vp = v - lr * c
                if vp <= 0.05:
                    continue
                finish = tick + c + h
                margin = 8 + 0.12 * (c + h)
                far = cell[1] < part
                if relax:
                    if finish > T_rel - 3:
                        continue
                    slack = T_rel - finish
                else:
                    slack = T_end - finish - margin
                    if slack < 0:
                        continue
                    if D is not None and not effect_end and far and dn is not None:
                        e = self._best(dn, rc)
                        if e is None:
                            continue
                        if c + e[1] * self.tpc * ffac * slow + 4 > D - tick:
                            continue
                fd = fire_dist(cell)
                u = 1.0 + max(0, 4 - fd) / 4.0
                if D is not None and far:
                    u *= 1.3
                if person:
                    u *= 2.0
                base = h_plan if h_plan is not None else 0.0
                detour = max(c + h - base, 0.5 * c, 4.0)
                score = vp * u / (detour + 12.0)
                out.append({"id": k, "cmd": cmd, "vp": vp, "c": c, "h": h,
                            "slack": slack, "score": score, "person": person})
            out.sort(key=lambda x: -x["score"])
            return out

        cands = candidates(False)
        if bag:
            cands_ok = [x for x in cands if not x["person"]]
            pers = [x for x in cands if x["person"]]
            if pers and (not cands_ok or pers[0]["score"] > cands_ok[0]["score"]):
                return home_now_cmd()
            if not cands_ok:
                return home_now_cmd()
            best = cands_ok[0]
            p = min(0.5, max(0.0, (30.0 - best["slack"]) / 60.0))
            if best["vp"] < p * bag_val:
                return home_now_cmd()
            if h_now is not None:
                extra = float(h_now) + (best["h"] - self.drop_t + self.pick_t) - best["c"]
                if float(h_now) <= 25 and extra <= 12:
                    return home_now_cmd()
            return best["cmd"]

        # empty bag
        if cands:
            return cands[0]["cmd"]
        rel = candidates(True)
        if rel:
            return rel[0]["cmd"]

        # fire crossing, empty bag only
        dfr, _ = self._search([rob] + [n for n in reach(rob) if n == rob], open_, burning, True)
        if rob not in dfr:
            dfr, _ = self._search([rob], open_ | {rob}, burning, True)
        dfh, _ = self._search(safe_all, open_, burning, True)
        bestf, bsc = None, -1.0
        for it in items:
            if it.get("where") != "floor":
                continue
            k = it.get("id")
            if k in self.skip_fire:
                continue
            v = float(it.get("value") or 0)
            if v <= 0:
                continue
            cmd = ("get", k, True)
            if not self._ok(cmd, tick):
                continue
            rc = reach(_t(it["cell"]))
            a = self._best(dfr, rc)
            b = self._best(dfh, rc)
            if a is None or b is None:
                continue
            slow = pslow if it.get("kind") == "person" else 1.0
            fcells = a[0] + b[0] * slow
            hc = fcells * self.tpc * self.hloss * 1.4 + 6
            if hc >= health - 10:
                continue
            tt = a[1] * self.tpc + b[1] * self.tpc * slow + self.pick_t + self.drop_t
            if tick + tt > T_rel - 3:
                continue
            sc = v / (tt + 10.0 + hc)
            if sc > bsc:
                bestf, bsc = cmd, sc
        if bestf is not None:
            return bestf

        # nothing to do now: wait (out of the fire) while value remains, else stop
        left = any(it.get("where") == "floor" and float(it.get("value") or 0) > 0 for it in items)
        if not left or ticks_left <= 5:
            return None
        if robot.get("in_fire"):
            cool = [c for c in safe_all if c not in burning]
            if cool:
                tgt = min(cool, key=lambda c: (abs(c[0] - rob[0]) + abs(c[1] - rob[1]), c))
                cmd = ("go", (tgt[0], tgt[1]), True)
                if tgt != rob and self._ok(cmd, tick):
                    return cmd
        return ("wait", 10)
```