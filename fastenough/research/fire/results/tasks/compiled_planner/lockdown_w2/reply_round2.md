The recorded games show four patterns that the new program acts on:
- **Far side first.** The planner fetches the items beyond the partition (rows 0–4) before anything else. It fills the bag across them, then takes near-side items on the way out, and banks about once. The old program often banked after each early pick (rooms 111 and 117). The door then shut with far items still on the floor, and those rooms only matched the reflex.
- **Door check everywhere.** The door check now covers every command that could leave the robot past the doorway: the relaxed pass, through-fire gets, and near-side gets started from the far side. Until the alarm sounds, the program assumes the deadline is the earliest possible: `max(earliest, now + warning + 1)`.
- **Leave the far side in time.** If the robot is past the doorway with nothing feasible to fetch there, it crosses back at once. With a load it also crosses if fire nears the doorway (fire within 2 cells), since a bag shut in or burnt on the far side is lost whole.
- **Stricter fire crossing.** Crossing is still only done with an empty bag. The health budget is larger and the robot must keep at least 25 health after it. This targets room 116, where a fire crossing killed the robot and lost the load.
- **Stop when nothing is left.** When nothing is reachable even through fire, the program stops instead of standing in the strip until the fire arrives.

```python
"""Fire / lockdown program, version 5.

Far side first while the doorway may still shut, one big trip, then near-side items, then bank.
Every command that could leave the robot beyond the partition is checked against the earliest
possible shutting (or the known deadline). Fire is crossed only with an empty bag and a wide health
budget. Failed commands are remembered so nothing loops.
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
        if self.same > 12:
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
        last = obs.get("last_command")
        res = obs.get("last_result") or {}
        if last is not None and res and not res.get("done", True):
            self.failed.add((_key(last), tick))
            if last[0] == "get" and len(last) > 1:
                if True in list(last[2:]):
                    self.skip_fire.add(last[1])
                else:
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
            if alarm.get("passed"):
                door_open = False
        if not door_open:
            open_ -= door
        part = min(c[1] for c in door) if door else 5

        robot = obs.get("robot") or {}
        rob = _t(robot.get("cell", (0, 0)))
        health = float(obs.get("health", 100) or 0)
        rob_far = rob[1] < part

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
        door_live = bool(alarm) and door_open
        dn = None
        if door_live:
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
        if door_live:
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
            h_plan = d[1] * self.tpc * ffac + self.drop_t if d is not None else None
        else:
            h_plan = float(h_now)

        def home_now_cmd():
            return self._home(obs, tick, h_now, glass_on, open_, burning, safe_all, rob)

        def fire_dist(cell):
            if not burning:
                return 99
            return min(max(abs(cell[0] - b[0]), abs(cell[1] - b[1])) for b in burning)

        if people and people.get("with_robot"):
            return home_now_cmd()
        if bag and health < 35:
            return home_now_cmd()

        # loaded on the far side and fire closing on the doorway: get out now
        if bag and rob_far and door_live and door:
            if min(fire_dist(c) for c in door) <= 2:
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

        def door_ok(cell, c, rc, slow):
            # can the robot still be on the near side before the doorway may shut?
            if D is None or effect_end:
                return True
            far = cell[1] < part
            if far:
                if dn is None:
                    return False
                e = self._best(dn, rc)
                if e is None:
                    return False
                return c + e[1] * self.tpc * ffac * slow + 5 <= D - tick
            if rob_far:
                return c - self.pick_t + 4 <= D - tick
            return True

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
                if not door_ok(cell, c, rc, slow):
                    continue
                finish = tick + c + h
                margin = 8 + 0.12 * (c + h)
                if relax:
                    if finish > T_rel - 3:
                        continue
                    slack = T_rel - finish
                else:
                    slack = T_end - finish - margin
                    if slack < 0:
                        continue
                far = cell[1] < part
                fd = fire_dist(cell)
                u = 1.0 + max(0, 4 - fd) / 3.0
                if door_live and far:
                    u *= 2.5
                if person:
                    u *= 2.0
                base = h_plan if h_plan is not None else 0.0
                detour = max(h - base, 0.0)
                score = vp * u / (c + 0.3 * detour + 12.0)
                out.append({"id": k, "cmd": cmd, "vp": vp, "c": c, "h": h, "far": far,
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
            if h_now is not None and not (door_live and best["far"]):
                extra = float(h_now) + (best["h"] - self.drop_t + self.pick_t) - best["c"]
                if float(h_now) <= 25 and extra <= 12 and best["c"] > 18:
                    return home_now_cmd()
            return best["cmd"]

        if cands:
            return cands[0]["cmd"]
        rel = candidates(True)
        if rel:
            return rel[0]["cmd"]

        # empty bag, stranded beyond a doorway that may shut: cross back now
        if rob_far and door_live and dn is not None:
            tgts = [c for c in near_src if c in dn and c[1] == part + 1 and c not in burning]
            if tgts and door:
                tgt = min(tgts, key=lambda c: (min(abs(c[0] - d[0]) for d in door), c))
                cmd = ("go", (tgt[0], tgt[1]))
                if tgt != rob and self._ok(cmd, tick):
                    return cmd

        # fire crossing, empty bag only
        dfr, _ = self._search([rob], open_ | {rob}, burning, True)
        dfh, _ = self._search(safe_all, open_, burning, True)
        bestf, bsc = None, -1.0
        any_reach = False
        for it in items:
            if it.get("where") != "floor":
                continue
            k = it.get("id")
            v = float(it.get("value") or 0)
            if v <= 0:
                continue
            cell = _t(it["cell"])
            rc = reach(cell)
            a = self._best(dfr, rc)
            b = self._best(dfh, rc)
            if a is None or b is None:
                continue
            any_reach = True
            if k in self.skip_fire:
                continue
            cmd = ("get", k, True)
            if not self._ok(cmd, tick):
                continue
            slow = pslow if it.get("kind") == "person" else 1.0
            fcells = a[0] + b[0] * slow
            hc = fcells * self.tpc * self.hloss * 2.0 + 8
            if health - hc < 25:
                continue
            tt = a[1] * self.tpc + b[1] * self.tpc * slow + self.pick_t + self.drop_t
            if tick + tt > T_rel - 5:
                continue
            if not door_ok(cell, a[1] * self.tpc + self.pick_t, rc, slow):
                continue
            start = float(it.get("start") or v)
            if it.get("burning"):
                v = v - self.iloss * start * a[1] * self.tpc
                if v <= 0.1:
                    continue
            sc = v / (tt + 10.0 + hc)
            if sc > bsc:
                bestf, bsc = cmd, sc
        if bestf is not None:
            return bestf

        if not any_reach or ticks_left <= 5:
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