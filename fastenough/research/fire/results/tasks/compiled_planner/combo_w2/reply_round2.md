The recorded games and last round's results show four problems:
- **Bags lost in trapped far halves.** In room 119 the robot kept collecting beyond the doorway, then tried every home variant and died. The program now counts fire creeping towards the doorway as a trap risk, just like the alarm. It goes home at once whenever no fire-free route home remains.
- **Wasted turns on home routes.** The previous program cycled through home variants that had no route. It now computes its own routes (fire-free and glass-free; glass allowed; fire allowed; both) with their health cost. It issues the cheapest one directly instead of trying routes one by one.
- **Health spent on doorway glass.** Ending health was 0 to 4 in rooms 114 to 116, and room 119 died. The old doorway sweep never fired. It now sweeps once whenever the far half cannot be reached without glass and holds enough value, so later crossings cost no health.
- **Items left behind fire.** Items behind fire are now fetched with ("get", k, True) or ("get", k, True, "glass"), but only when the health for the walk there and back home stays within budget.
- **Kept from last round:** value-per-tick ranking, alarm trap probability, batching items before banking, and the person handling.
- **When idle with an empty bag:** the robot steps away from fire, then waits briefly or stops.

```python
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _t(x):
    if isinstance(x, (list, tuple)):
        return tuple(_t(y) for y in x)
    return x


def _bfs(sources, passable):
    dist = {}
    dq = deque()
    for s in sources:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c]
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n in passable and n not in dist:
                dist[n] = d + 1
                dq.append(n)
    return dist


def _dij(starts, open_, cost, reverse=False):
    dist = {}
    pq = []
    for s in starts:
        if s in dist:
            continue
        dist[s] = (0, 0)
        heapq.heappush(pq, (0, 0, s))
    while pq:
        h, st, c = heapq.heappop(pq)
        if dist.get(c) != (h, st):
            continue
        wc = cost(c) if reverse else 0
        if reverse and wc is None:
            continue
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n not in open_:
                continue
            w = cost(n)
            if w is None:
                continue
            if reverse:
                w = wc
            nd = (h + w, st + 1)
            od = dist.get(n)
            if od is None or nd < od:
                dist[n] = nd
                heapq.heappush(pq, (nd[0], nd[1], n))
    return dist


def _best(dm, cells):
    b = None
    for c in cells:
        v = dm.get(c)
        if v is not None and (b is None or v < b):
            b = v
    return b


def _rd(dm, cell):
    best = None
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            v = dm.get((cell[0] + di, cell[1] + dj))
            if v is not None and (best is None or v < best):
                best = v
    return best


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.failed = {}
        self.hist = []
        self.swept_try = False
        self.waits = 0

    def ok(self, cmd, tick, cool=20):
        f = self.failed.get(cmd)
        if f is None:
            return True
        if f[1] >= 3:
            return False
        return tick - f[0] >= cool

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.ok(("home",), obs.get("tick", 0), 8):
                    return ("home",)
            except Exception:
                pass
            return ("wait", 5)

    def _decide(self, obs):
        t = obs["tick"]
        tl = obs["ticks_left"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            k = _t(last)
            f = self.failed.get(k)
            c = (f[1] + 1) if f else 1
            if res.get("reason") == "refused" and k and k[0] == "get":
                c = 3
            self.failed[k] = (t, c)

        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.hist.append((t, share))

        g = obs["grid"]
        open_ = set(_t(c) for c in g["open"])
        burn = set(_t(c) for c in g["burning"])
        rc = _t(obs["robot"]["cell"])
        open_.add(rc)
        safe_from = g.get("safe_rows_from", 11)

        al = obs.get("alarm")
        glass = obs.get("glass")
        people = obs.get("people")
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value", 1.0) or 1.0
        costs = obs.get("costs", {}) or {}
        pick_t = costs.get("pick_ticks", 10)
        loss_i = costs.get("item_loss_per_tick", 0.02)
        gl = set(_t(c) for c in (glass.get("cells") or [])) if glass else set()
        dmg = (glass.get("damage", 15) or 15) if glass else 0

        door_cells = []
        if al and al.get("door_cells"):
            door_cells = [_t(c) for c in al["door_cells"]]
        pj = door_cells[0][1] if door_cells else 5
        if not door_cells:
            door_cells = [c for c in open_ if c[1] == pj]

        def mk(f_ok, g_ok):
            def cost(c):
                h = 0
                if c in burn:
                    if not f_ok:
                        return None
                    h += 8
                if c in gl:
                    if not g_ok:
                        return None
                    h += dmg
                return h
            return cost

        P0 = _dij([rc], open_, mk(False, False))
        PG = _dij([rc], open_, mk(False, True)) if gl else P0
        PF = _dij([rc], open_, mk(True, False))
        PFG = _dij([rc], open_, mk(True, True)) if gl else PF
        safe = [c for c in open_ if c[1] >= safe_from]
        R = _dij(safe, open_, mk(True, True), True)
        RG = _dij([c for c in safe if c not in burn], open_, mk(False, True), True)

        pas = (open_ - burn) | {rc}
        d_near = _bfs([c for c in pas if c[1] > pj], pas)
        d_near_all = _bfs([c for c in open_ if c[1] > pj], open_)
        d_fire = _bfs(list(burn), open_)
        robot_far = rc[1] <= pj

        p_ids = set()
        slow = 2
        loss_p = 0.05
        help_t = 20
        carrying = False
        if people:
            p_ids = set(people.get("ids") or [])
            slow = people.get("slow", 2) or 2
            loss_p = people.get("loss_per_tick_in_fire", 0.05) or 0.05
            help_t = people.get("help_up_ticks", 20) or 20
            if people.get("with_robot"):
                carrying = True
        if any(b in p_ids for b in bag):
            carrying = True

        eff = tl
        past = [h for h in self.hist if 20 <= t - h[0] <= 80]
        if past:
            h0 = max(past, key=lambda h: h[0])
            rate = (share - h0[1]) / max(1, t - h0[0])
            if rate > 1e-5:
                eff = min(eff, (end - share) / rate * 0.8)

        effect_end = bool(al and al.get("effect") == "end")
        door_open = bool(al) and not al.get("passed") and al.get("door_open") is not False

        def ptrap(T):
            if not al:
                return 0.0
            if al.get("passed") or al.get("door_open") is False:
                return 1.0
            if al.get("deadline") is not None:
                return 1.0 if T > al["deadline"] - 3 else 0.0
            lo = max(al.get("earliest", 0) or 0, t + (al.get("warning", 0) or 0))
            hi = al.get("latest", lo) or lo
            if T <= lo:
                return 0.0
            if T >= hi or hi <= lo:
                return 1.0
            return (T - lo) / float(hi - lo)

        fd_door = None
        for c in door_cells:
            v = d_fire.get(c)
            if v is not None and (fd_door is None or v < fd_door):
                fd_door = v

        def pfire(Tback):
            if fd_door is None:
                return 0.0
            m = fd_door * 9 - Tback
            if m < 0:
                return 0.8
            if m < 30:
                return 0.4
            return 0.0

        def home_cmd(mult=1):
            opts = []
            for dm, cmd, ng in ((P0, ("home",), False), (PG, ("home", "glass"), True),
                                (PF, ("home", True), False), (PFG, ("home", True, "glass"), True)):
                if ng and not gl:
                    continue
                b = _best(dm, safe)
                if b is None or not self.ok(cmd, t, 8):
                    continue
                opts.append((b[0] * mult * 2 + b[1] * 4 * mult, b, cmd))
            if not opts:
                for cmd in (("home", True), ("home",)):
                    if self.ok(cmd, t, 8):
                        return cmd, None
                return None, None
            opts.sort(key=lambda o: o[0])
            return opts[0][2], opts[0][1]

        if carrying:
            hc, _ = home_cmd(slow)
            return hc if hc else ("wait", 5)

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor" and (it.get("value") or 0) > 0]
        far_value = sum(it["value"] for it in floor if it["cell"][1] < pj)

        # sweep the doorway glass once if the far half needs glass to reach
        if (not self.swept_try and gl and not robot_far and not bag and far_value >= 6
                and t < 40 and (not al or (door_open and (al.get("deadline") is None
                                                          or al["deadline"] - t > 60)))):
            plain_far = any(c in P0 for c in open_ if c[1] < pj)
            if not plain_far:
                dg = [c for c in door_cells if c in gl]
                self.swept_try = True
                if dg:
                    c = min(dg, key=lambda x: abs(x[0] - rc[0]) + abs(x[1] - rc[1]))
                    cmd = ("clear", c)
                    if self.ok(cmd, t):
                        return cmd

        stake_near = 0.6 * sum(it["value"] for it in floor
                               if it["cell"][1] > pj and it.get("ticks_to_get") is not None)
        dn_robot = d_near.get(rc)
        if dn_robot is None:
            dn_robot = d_near_all.get(rc, 4)

        cands = []
        for it in floor:
            k = it["id"]
            person = it.get("kind") == "person" or k in p_ids
            if person and bag:
                continue
            cell = _t(it["cell"])
            rcells = [(cell[0] + a, cell[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            act = help_t if person else pick_t
            opts = []
            if it.get("ticks_to_get") is not None:
                opts.append((0, it["ticks_to_get"], ("get", k)))
            if gl:
                b = _best(PG, rcells)
                if b is not None and b[0] > 0:
                    opts.append((b[0], b[1] * 4 + act, ("get", k, "glass")))
            b = _best(PF, rcells)
            if b is not None and b[0] > 0:
                opts.append((b[0] * 1.3, b[1] * 4 + act, ("get", k, True)))
            if gl:
                b = _best(PFG, rcells)
                if b is not None and b[0] > 0:
                    opts.append((b[0] * 1.3, b[1] * 4 + act, ("get", k, True, "glass")))
            opts = [o for o in opts if self.ok(o[2], t)]
            if not opts:
                continue
            sl = slow if person else 1
            hb = _best(R, rcells)
            hh = hb[0] * sl * 1.2 if hb is not None else 999
            rg = _best(RG, rcells)
            hsteps = rg[1] if rg is not None else (hb[1] if hb is not None else 15)
            home_from = hsteps * 4 * sl + 5
            margin = 10 + (10 if (bag or person) else 0)
            opts = [o for o in opts if health - o[0] - hh - margin > 0]
            if not opts:
                continue
            hcost, ticks, cmd = min(opts, key=lambda o: o[0] * 2 + o[1])
            far = cell[1] < pj
            v = it["value"]
            if it.get("burning"):
                v -= (it.get("start") or v) * (loss_p if person else loss_i) * ticks
            if v <= 0.05:
                continue
            if ticks + home_from + 5 > eff:
                continue
            P = 0.0
            if far or robot_far:
                if far:
                    dn = _rd(d_near, cell)
                    extra = 0.0
                    if dn is None:
                        dn = _rd(d_near_all, cell)
                        extra = 0.5
                        if dn is None:
                            continue
                    Tb = ticks + dn * 4 * sl * 1.15 + 6
                else:
                    extra = 0.0
                    Tb = dn_robot * 4 * 1.15 + 6
                P = max(ptrap(t + Tb), pfire(Tb), extra)
            if effect_end:
                P = max(P, ptrap(t + ticks + home_from))
            stake = bag_value + stake_near - (0.6 * it["value"] if not far else 0)
            hw = 0.03 + (0.08 if health - hcost - hh < 40 else 0.0)
            ev = v * (1 - P) - P * max(stake, 0) - hw * hcost
            if ev <= 0:
                continue
            tm = ticks + (home_from if person else 0.5 * home_from)
            urg = 1.0
            fd = d_fire.get(cell)
            if fd is not None and fd <= 3:
                urg *= 2.0 if person else 1.4
            if far and al and not al.get("passed") and al.get("deadline") is None:
                urg *= 1.5
            cands.append((ev * urg / max(tm, 1.0), cmd, ticks, home_from, person))
        cands.sort(key=lambda c: -c[0])

        if bag:
            hcmd, hinfo = home_cmd(1)
            home_est = (hinfo[1] * 4 + 5) if hinfo is not None else 30
            no_clean = _best(PG, safe) is None
            forced = (health < 35 or (end - share) < 0.07
                      or eff < home_est + 20
                      or (effect_end and al and al.get("on"))
                      or (effect_end and ptrap(t + home_est + 30) > 0.25)
                      or (robot_far and al and al.get("on"))
                      or (robot_far and pfire(dn_robot * 4 + 20) > 0.3)
                      or no_clean
                      or bag_value >= 0.45 * total)
            best = next((c for c in cands if not c[4]), None)
            if not forced and best is not None:
                detour = best[2] + best[3] - home_est
                if best[2] <= 50 and detour <= max(15, 1.2 * best[3]):
                    return best[1]
            if hcmd:
                return hcmd
            if best is not None:
                return best[1]
            return ("wait", 5)

        if cands:
            self.waits = 0
            return cands[0][1]
        if robot_far and al and al.get("on") and not al.get("passed"):
            tgt = [c for c in pas if c[1] == pj + 1]
            if tgt:
                c = min(tgt, key=lambda x: abs(x[0] - rc[0]) + abs(x[1] - rc[1]))
                cmd = ("go", c)
                if self.ok(cmd, t, 8):
                    return cmd
        fr = d_fire.get(rc)
        if fr is not None and fr <= 1:
            spots = [c for c in P0 if c != rc]
            if spots:
                c = max(spots, key=lambda x: (min(d_fire.get(x, 30), 30),
                                              x[1] >= safe_from, -P0[x][1]))
                if d_fire.get(c, 30) > fr:
                    cmd = ("go", c)
                    if self.ok(cmd, t, 8):
                        return cmd
        if floor and self.waits < 6 and eff > 40:
            self.waits += 1
            return ("wait", 10)
        return None
```