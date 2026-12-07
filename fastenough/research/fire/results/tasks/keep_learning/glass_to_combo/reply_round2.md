The recorded games show four problems, and the new program changes each one:

1. **The person was fetched too late.** The planner went for the person (worth 12) at once, over glass, while the doorway was surely open. The old program filled its bag with near items first. A person needs an empty bag, so by the time it banked, the person was gone. The person also lost its slot because the fire forecast was too pessimistic (1 cell per 7.5 ticks, against the ~25 seen). Now: with an empty bag the person goes first if it is worth ≥4. With a bag, the program banks first when home is ≤45 ticks away and the person will still be reachable.
2. **It waited in the safe strip while far items were safe to fetch.** The alarm sounds 30 ticks before the door shuts. A far item is now safe whenever every point of the trip is within that warning of the near side. Such items count only the chance of being interrupted, not of being trapped.
3. **It reacts to the alarm.** When it sounds and the robot is beyond the partition, the robot leaves in time: it banks if it holds a bag, otherwise it walks to the near side.
4. **It no longer dies when home is blocked.** In room 115 it stood waiting until it died. Failed "home"/"go" commands are now retried after 8 ticks, not 40. When all homes fail, it walks toward the safe strip through fire, or out of the fire.

The end-of-fire estimate is also a little less cautious. Everything else that beat the reflex is kept: the doorway sweep, crossing fire when it costs little health, and protecting the bag.

```python
import math
import heapq
from collections import deque

BIG = 10 ** 6
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))


def _key(x):
    if isinstance(x, (list, tuple)):
        return tuple(_key(y) for y in x)
    return x


def _num(x, d):
    try:
        if x is None or isinstance(x, bool):
            return d
        return float(x)
    except Exception:
        return d


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.failed = {}
        self.hist = []
        self.door_sweeps = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                try:
                    return ("home", True, "glass") if obs.get("bag") else ("wait", 10)
                except Exception:
                    return None

    def _note_failure(self, obs):
        last = obs.get("last_command")
        res = obs.get("last_result")
        if last is not None and isinstance(res, dict) and not res.get("done"):
            self.failed[_key(last)] = obs.get("tick", 0) or 0

    def _failed(self, cmd, tick):
        t = self.failed.get(_key(cmd))
        if t is None:
            return False
        win = 8 if cmd and cmd[0] in ("home", "go", "wait") else 40
        return tick - t < win

    def _home_cmd(self, obs, tick):
        h = obs.get("home") or {}
        opts = []
        if h.get("ticks") is not None:
            opts.append(("home",))
        opts += [("home", True, "glass"), ("home", "glass"), ("home", True), ("home",)]
        for o in opts:
            if not self._failed(o, tick):
                return o
        return ("wait", 3)

    def _person_ids(self, obs):
        p = obs.get("people") or {}
        try:
            return set(p.get("ids") or [])
        except Exception:
            return set()

    def _fallback(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0) or 0
        bag = obs.get("bag") or []
        if bag:
            return self._home_cmd(obs, tick)
        best = None
        left = False
        for it in obs.get("items") or []:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0:
                continue
            left = True
            if it.get("ticks_to_get") is None:
                continue
            cmd = ("get", it["id"])
            if self._failed(cmd, tick):
                continue
            if best is None or it["value"] > best[0]:
                best = (it["value"], cmd)
        if best:
            return best[1]
        return ("wait", 10) if left else None

    def _decide(self, obs):
        self._note_failure(obs)
        tick = int(_num(obs.get("tick"), 0))
        grid = obs["grid"]
        nx = int(_num(grid.get("nx"), 16))
        safe_from = int(_num(grid.get("safe_rows_from"), 11))
        open_set = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        g = obs.get("glass") or {}
        if not isinstance(g, dict):
            g = {}
        glass = set(tuple(c) for c in (g.get("cells") or []))
        dmg = _num(g.get("damage"), 15.0)
        costs = obs.get("costs") or {}
        tw = _num(costs.get("ticks_per_cell"), 4.0) or 4.0
        pick_t = _num(costs.get("pick_ticks"), 10.0)
        drop_t = _num(costs.get("drop_ticks"), 5.0)
        loss = _num(costs.get("item_loss_per_tick"), 0.02)
        hloss = _num(costs.get("health_loss_per_tick"), 2.0)
        health = _num(obs.get("health"), 100.0)
        robot = tuple(obs["robot"]["cell"])
        in_safe = bool((obs.get("robot") or {}).get("in_safe"))
        bag = list(obs.get("bag") or [])
        bag_value = _num(obs.get("bag_value"), 0.0)
        total_value = _num(obs.get("total_value"), 1.0) or 1.0
        items = obs.get("items") or []
        h = obs.get("home") or {}

        # ---- people
        people = obs.get("people") or {}
        if not isinstance(people, dict):
            people = {}
        person_ids = self._person_ids(obs)
        slow = _num(people.get("slow"), 2.0) if people else 1.0
        slow = max(1.0, slow)
        help_t = _num(people.get("help_up_ticks"), 20.0)
        ploss = _num(people.get("loss_per_tick_in_fire"), 0.05)
        carrying_person = any(b in person_ids for b in bag)
        wr = people.get("with_robot") if people else None
        if wr is True or (isinstance(wr, (list, tuple)) and len(wr) > 0):
            carrying_person = True
        if isinstance(wr, int) and not isinstance(wr, bool) and wr in person_ids:
            carrying_person = True
        for it in items:
            if (it.get("kind") == "person" or it.get("id") in person_ids) and it.get("where") == "bag":
                carrying_person = True

        # ---- alarm
        alarm = obs.get("alarm")
        door_cells = set()
        door_open = True
        d_end = False
        alarm_on = False
        dlo = dhi = None
        warn = 30.0
        lo_r = hi_r = None
        if isinstance(alarm, dict):
            door_cells = set(tuple(c) for c in (alarm.get("door_cells") or []))
            do = alarm.get("door_open")
            door_open = bool(do) if do is not None else not alarm.get("passed")
            if alarm.get("passed"):
                door_open = False
            d_end = alarm.get("effect") == "end"
            alarm_on = bool(alarm.get("on"))
            ea = _num(alarm.get("earliest"), 100.0)
            la = _num(alarm.get("latest"), 300.0)
            warn = _num(alarm.get("warning"), 30.0)
            if door_open:
                if alarm_on and alarm.get("deadline") is not None:
                    dlo = dhi = _num(alarm.get("deadline"), tick)
                else:
                    dlo = max(ea, tick + warn + 1)
                    dhi = max(dlo, la)
                    lo_r = max(ea - warn, float(tick))
                    hi_r = max(lo_r + 1.0, la - warn)

        def prob(tn):
            if dlo is None:
                return 0.0
            if dhi <= dlo:
                return 0.0 if tn <= dlo else 1.0
            return min(1.0, max(0.0, (tn - dlo) / (dhi - dlo)))

        walk = open_set | glass
        nonwall = walk | burning | {robot}
        if not door_open:
            nonwall -= (door_cells - {robot})

        # ---- partition
        prow = None
        if door_cells:
            prow = min(c[1] for c in door_cells)
        else:
            best_cnt = None
            for j in range(1, max(2, safe_from - 1)):
                cnt = sum(1 for i in range(nx) if (i, j) in nonwall)
                if best_cnt is None or cnt < best_cnt:
                    best_cnt, prow = cnt, j
            if best_cnt is None or best_cnt > max(1, nx // 3) or best_cnt == 0:
                prow = None
        if door_cells:
            D = set(door_cells)
        else:
            D = set(c for c in nonwall if prow is not None and c[1] == prow)

        def far(c):
            return prow is not None and c[1] < prow

        if not door_open and far(robot):
            return None

        # ---- fire distance
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for d in N4:
                n = (c[0] + d[0], c[1] + d[1])
                if n in nonwall and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)
        fd_door = min([fd.get(c, BIG) for c in D]) if D else BIG

        # ---- distance to near side
        dnear = {}
        if prow is not None:
            dq = deque()
            for c in nonwall:
                if c[1] > prow:
                    dnear[c] = 0
                    dq.append(c)
            while dq:
                c = dq.popleft()
                for d in N4:
                    n = (c[0] + d[0], c[1] + d[1])
                    if n in nonwall and n not in dnear:
                        dnear[n] = dnear[c] + 1
                        dq.append(n)

        # ---- time left
        s = _num(obs.get("burning_share"), 0.0)
        e = _num(obs.get("end_share"), 0.5) or 0.5
        ticks_left = _num(obs.get("ticks_left"), 500.0)
        n_now = len(burning)
        self.hist.append((tick, s, n_now))
        rem = float(ticks_left)
        if s > 0.005 and tick > 0:
            rate = s / float(tick)
            for (t0, s0, n0) in self.hist:
                if 25 <= tick - t0 <= 120:
                    rate = max(rate, (s - s0) / float(tick - t0))
                    break
            est_lin = (e - s) / rate if rate > 0 else BIG
            est_sq = tick * (math.sqrt(e / s) - 1.0) if s < e else 0.0
            est = math.sqrt(max(1.0, est_lin) * max(1.0, est_sq))
            rem = min(rem, 0.92 * est)

        tpc = 20.0
        for (t0, s0, n0) in self.hist:
            if 15 <= tick - t0 <= 80:
                dr = math.sqrt(n_now / 2.0) - math.sqrt(n0 / 2.0)
                if dr > 0.05:
                    tpc = (tick - t0) / dr
                break
        tpc = max(8.0, min(30.0, tpc))
        ptpc = 0.8 * tpc

        def burn_at(c, t):
            f = fd.get(c, BIG)
            if f >= BIG:
                return False
            return f == 0 or f * ptpc <= t

        lam = 0.4 if health > 70 else (1.0 if health > 40 else 2.5)

        def dij(starts, t0, fire, gl, lw, sf=1.0):
            dist = {}
            heap = []
            for c in starts:
                if c in nonwall:
                    dist[c] = (0.0, 0.0, 0.0)
                    heap.append((0.0, 0.0, 0.0, c))
            heapq.heapify(heap)
            step = tw * sf
            while heap:
                cst, tk, hp, c = heapq.heappop(heap)
                if dist.get(c, (BIG,))[0] < cst:
                    continue
                for d in N4:
                    n = (c[0] + d[0], c[1] + d[1])
                    if n not in nonwall:
                        continue
                    isg = n in glass
                    if isg and not gl:
                        continue
                    if n in burning and not fire:
                        continue
                    nt = tk + step
                    nh = hp + (dmg if isg else 0) + (hloss * step if burn_at(n, t0 + nt) else 0)
                    nc = nt + lw * nh
                    if n not in dist or nc < dist[n][0]:
                        dist[n] = (nc, nt, nh)
                        heapq.heappush(heap, (nc, nt, nh, n))
            return dist

        def best_safe(dist):
            b = None
            for c, (cst, tk, hp) in dist.items():
                if c[1] >= safe_from and c not in burning:
                    if b is None or cst < b[0]:
                        b = (cst, tk, hp, c)
            return b

        rsf = slow if carrying_person else 1.0
        m0 = dij([robot], 0, False, False, lam, rsf)
        m1 = dij([robot], 0, False, True, lam, rsf)
        m2 = dij([robot], 0, True, True, lam, rsf)
        home_est = {}
        for name, m in (("free", m0), ("glass", m1), ("fire", m2)):
            b = best_safe(m)
            if b is not None:
                home_est[name] = (b[1] + drop_t, b[2], b[3])
        if h.get("ticks") is not None:
            th_now = _num(h.get("ticks"), 0.0)
            if carrying_person:
                th_now = (th_now - drop_t) * slow + drop_t
            hp_home = home_est.get("free", (0, 0))[1]
        elif home_est:
            bb = min(home_est.values(), key=lambda x: x[0] + 3.0 * x[1])
            th_now, hp_home = bb[0], bb[1]
        else:
            th_now, hp_home = BIG, BIG

        def goto(pred):
            for m, extra in ((m0, ()), (m1, ("glass",)), (m2, (True,)), (m2, (True, "glass"))):
                bc = None
                for c, v in m.items():
                    if c == robot or c in burning or c not in open_set or not pred(c):
                        continue
                    k = (v[0], -min(fd.get(c, BIG), 8), c)
                    if bc is None or k < bc[0]:
                        bc = (k, c)
                if bc is None:
                    continue
                cmd = ("go", (bc[1][0], bc[1][1])) + extra
                if not self._failed(cmd, tick):
                    return cmd
            return None

        def home():
            opts = []
            if h.get("ticks") is not None:
                opts.append(("home",))
            if "glass" in home_est:
                opts.append(("home", "glass"))
            opts += [("home", True, "glass"), ("home", "glass"), ("home", True), ("home",)]
            for o in opts:
                if not self._failed(o, tick):
                    return o
            gg = goto(lambda c: c[1] >= safe_from)
            if gg:
                return gg
            if robot in burning:
                gg = goto(lambda c: True)
                if gg:
                    return gg
            return ("wait", 3)

        if carrying_person:
            return home()

        ret_cache = {}

        def ret_leg(r, t1, sf):
            kk = (r, int(t1 // 8), sf)
            if kk not in ret_cache:
                ret_cache[kk] = best_safe(dij([r], t1, True, True, 3.0, sf))
            return ret_cache[kk]

        # ---- floor inventory
        floor_left = []
        near_val = 0.0
        far_val = 0.0
        for it in items:
            if it.get("where") != "floor":
                continue
            v = _num(it.get("value"), 0.0)
            if v <= 0.05:
                continue
            c = tuple(it["cell"])
            if not door_open and prow is not None and far(c) != far(robot):
                continue
            floor_left.append(it)
            if far(c):
                far_val += v
            else:
                near_val += v

        robot_abort = dnear.get(robot, 0) * tw * rsf + 4 <= warn

        # ---- candidates
        cands = []
        pcands = []
        for it in floor_left:
            is_p = it.get("kind") == "person" or it.get("id") in person_ids
            v = _num(it.get("value"), 0.0)
            c = tuple(it["cell"])
            k = it["id"]
            R = [(c[0] + a, c[1] + b) for a, b in N8]
            R = [r for r in R if r in nonwall]
            pk = help_t if is_p else pick_t
            sf = slow if is_p else 1.0
            options = []
            if it.get("ticks_to_get") is not None:
                options.append((("get", k), m0, _num(it.get("ticks_to_get"), 0.0), False))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                options.append((("get", k, "glass"), m1, _num(og.get("cells_away"), 0.0) * tw + pk, False))
            if not options:
                options.append((("get", k, True, "glass"), m2, None, True))
            start = _num(it.get("start"), v) or v
            lpt = (ploss if is_p else loss) * start
            for cmd, m, t_obs, firey in options:
                if self._failed(cmd, tick):
                    continue
                rs = [(m[r], r) for r in R if r in m]
                if not rs:
                    continue
                (cst, tk, hp), r = min(rs, key=lambda x: (x[0][0], x[1]))
                t1 = t_obs if t_obs is not None else tk + pk
                hp1 = hp + (hloss * pk if burn_at(r, t1) else 0)
                b = ret_leg(r, t1, sf)
                if b is None:
                    continue
                t2 = b[1] + drop_t + tw * sf
                hp2 = b[2] * (1.3 if is_p else 1.0)
                if t1 + t2 + 8 > rem:
                    continue
                margin = 12 + (10 if firey else 0)
                if health - hp1 - hp2 < margin:
                    continue
                if it.get("burning"):
                    v_at = v - lpt * t1
                else:
                    f = fd.get(c, BIG)
                    lt = t1 - f * ptpc if f < BIG else -1
                    v_at = v - (lpt * lt if lt > 0 else 0.0)
                v_at = min(v_at, v)
                if v_at <= 0.05:
                    continue
                p = 0.0
                pint = 0.0
                tn = tick + t1
                if dlo is not None:
                    if d_end:
                        tn = tick + t1 + t2 + 3
                        p = prob(tn)
                    elif far(c) or far(robot):
                        cr = dnear.get(r)
                        if cr is None:
                            p = 1.0
                        else:
                            crt = cr * tw * sf
                            tn = tick + t1 + crt + 4
                            if alarm_on:
                                p = 0.0 if tn <= dlo else 1.0
                            elif crt + 4 <= warn and robot_abort and lo_r is not None:
                                p = 0.0
                                pint = min(1.0, max(0.0, (tick + t1 - lo_r) / (hi_r - lo_r)))
                            else:
                                p = prob(tn)
                if p > (0.25 if is_p else 0.3):
                    continue
                lossv = bag_value + (0.0 if d_end else 0.5 * near_val)
                gain = v_at * (1 - p) * (1 - pint) - p * lossv
                if gain <= 0.05:
                    continue
                rc = fd.get(c, BIG)
                urg = 1.0 + 1.5 * math.exp(-min(rc, 50) / 4.0)
                if far(c) and dlo is not None and not d_end:
                    urg *= 1.0 + 1.5 * math.exp(-max(0.0, dlo - tick) / 120.0)
                if is_p:
                    denom = t1 + 0.6 * t2 + lam * (hp1 + hp2) + 12.0
                else:
                    denom = t1 + lam * hp1 + 12.0
                rec = {"pri": gain * urg / denom, "cmd": cmd, "t1": t1, "t2": t2, "v": v_at,
                       "cell": c, "p": p, "person": is_p, "gain": gain, "tn": tn}
                if is_p:
                    pcands.append(rec)
                    if bag:
                        continue
                cands.append(rec)

        best = max(cands, key=lambda x: x["pri"]) if cands else None

        # ---- alarm sounding while beyond the partition: leave in time
        if door_open and alarm_on and not d_end and prow is not None and far(robot) and dlo is not None:
            ttd = dlo - tick
            need = dnear.get(robot, BIG) * tw * rsf + 6
            if best is None or need >= ttd - 4:
                if bag:
                    return home()
                gg = goto(lambda c: c[1] >= safe_from) or goto(lambda c: c[1] >= prow + 2)
                if gg:
                    return gg
                return home() if bag else ("wait", 2)

        # ---- doorway sweep
        door_glass = [c for c in D if c in glass and c not in burning]
        door_clean = [c for c in D if c not in glass and c not in burning and c in nonwall]
        if door_open and prow is not None and door_glass and not door_clean \
                and self.door_sweeps < 2 and not alarm_on:
            will_cross = any(far(x["cell"]) != far(robot) for x in cands + pcands) or (far(robot) and bag)
            ok_time = (not bag) or th_now + 30 < rem
            if will_cross and far_val >= 0.1 * total_value and ok_time \
                    and (fd_door >= BIG or fd_door * ptpc > 40):
                cand = [c for c in door_glass if not self._failed(("clear", c), tick)]
                if cand:
                    tgt = min(cand, key=lambda c: abs(c[0] - robot[0]) + abs(c[1] - robot[1]))
                    if abs(tgt[0] - robot[0]) + abs(tgt[1] - robot[1]) <= 7:
                        self.door_sweeps += 1
                        return ("clear", (tgt[0], tgt[1]))

        # ---- person first with an empty bag
        if not bag and not d_end:
            fp = [x for x in pcands if x["gain"] >= 4 and x["p"] <= 0.2]
            if fp:
                x = max(fp, key=lambda y: y["gain"] / (y["t1"] + y["t2"] + 1.0))
                return x["cmd"]

        # ---- with a bag
        if bag:
            if d_end and alarm_on:
                return home()
            if th_now + 10 >= rem:
                return home()
            if hp_home + 20 >= health:
                return home()
            if best is None:
                return home()
            # bank so the person can be fetched
            if not d_end:
                pp = [x for x in pcands if x["gain"] >= 4]
                if pp and th_now <= 45:
                    x = max(pp, key=lambda y: y["gain"])
                    if dlo is not None and (far(x["cell"]) or far(robot)):
                        ok = prob(x["tn"] + 2 * th_now) <= 0.25
                    else:
                        ok = True
                    cheap = best["t1"] <= 14 and best["v"] >= 1.0
                    if ok and not cheap:
                        return home()
            if best["t1"] + best["t2"] > 0.6 * rem and bag_value > best["v"]:
                return home()
            if (not far(robot)) and far(best["cell"]) and bag_value >= 2 \
                    and h.get("ticks") is not None and _num(h.get("ticks"), BIG) <= 30:
                return home()

        if best is None:
            if bag:
                return home()
            if not floor_left:
                return None
            return self._park(robot, in_safe, burning, fd, open_set, safe_from, m0, m1, m2, tick)

        return best["cmd"]

    def _park(self, robot, in_safe, burning, fd, open_set, safe_from, m0, m1, m2, tick):
        fr = fd.get(robot, BIG)
        if in_safe and robot not in burning and fr >= 4:
            return ("wait", 10)
        for m, extra in ((m0, ()), (m1, ("glass",)), (m2, (True,)), (m2, (True, "glass"))):
            cs = [(-min(fd.get(c, BIG), 8), v[0], c) for c, v in m.items()
                  if c[1] >= safe_from and c in open_set and c not in burning]
            if not cs:
                continue
            cs.sort()
            tgt = cs[0][2]
            if tgt == robot:
                return ("wait", 10)
            cmd = ("go", (tgt[0], tgt[1])) + extra
            if not self._failed(cmd, tick):
                return cmd
        return ("wait", 10)
```