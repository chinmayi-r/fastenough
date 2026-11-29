The previous program scored 0.533 against the reflex's 0.588. Three faults account for most of the gap.

- **Waiting with value still on the floor (118, 115, 117).** It sat on "wait 10" for 200+ ticks while items worth fetching were left. Its doorway rule required a whole far-side trip to fit inside the next 30 ticks once tick passed about 70. That shut out every item beyond the partition long before the alarm.
- **The correct doorway rule.** The alarm always gives `warning` ticks, and a walk re-plans every cell. So a far-side trip is safe whenever pick + walk back through the doorway fits inside max(earliest − arrival, warning), or inside the known deadline once the alarm is on. The program now uses that rule, with a 2-tick margin.
- **Far side first.** Items beyond the partition get a larger score bonus while the doorway is open, because near-side items stay reachable after it shuts.
- **Deaths while waiting (114, 115, 116, 119).** It stood still in the safe strip while fire reached it. The waiting routine now walks to the open safe-strip cell farthest from fire and waits in 5-tick steps.
- **"end" effect.** The same rule is applied to the whole way home. With a bag, it banks before the deadline.
- **Fire timing.** The fire-arrival and burning-share forecasts are a little less pessimistic. Multi-item trips, single-cell walking and the strict bag test are kept.

```python
"""Alarm-task program v3: correct alarm invariant (warning-based), far side first, safe waiting away from fire."""

import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _path(par, end):
    out = []
    c = end
    while c is not None:
        out.append(c)
        c = par.get(c)
    out.reverse()
    return out


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        c = rules.get("costs") or {}
        self.wt = float(c.get("ticks_per_cell", 4) or 4)
        self.pt = float(c.get("pick_ticks", 10) or 10)
        self.dt = float(c.get("drop_ticks", 5) or 5)
        self.loss = float(c.get("item_loss_per_tick", 0.02) or 0.02)
        self.hl = float(c.get("health_loss_per_tick", 2.0) or 2.0)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.fire0 = None
        self.t0 = 0
        self.hist = []
        self.fails = 0
        self.pickfail = {}
        self.skip = set()
        self.target = None
        self.pas = set()
        self.burn = set()
        self.eta = {}
        self.sf = 11
        self.door_row = 5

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

    # ------------------------------------------------------------------ search helpers
    def _bfs(self, start, t0, use_eta, buf, goal=None):
        dist = {start: 0}
        par = {start: None}
        dq = deque([start])
        while dq:
            c = dq.popleft()
            d = dist[c]
            if goal is not None and goal(c):
                return dist, par, c
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n in dist or n not in self.pas or n in self.burn:
                    continue
                if use_eta and t0 + self.wt * (d + 1) + buf >= self.eta.get(n, INF):
                    continue
                dist[n] = d + 1
                par[n] = c
                dq.append(n)
        return dist, par, None

    def _dijk(self, start, goal):
        best = {start: 0}
        par = {start: None}
        h = [(0, 0, start)]
        while h:
            cost, st, c = heapq.heappop(h)
            if best.get(c, INF) < cost:
                continue
            if goal(c):
                p = _path(par, c)
                nb = sum(1 for q in p[1:] if q in self.burn)
                return p, st, nb
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in self.pas:
                    continue
                nc = cost + 1 + (6 if n in self.burn else 0)
                if nc < best.get(n, INF):
                    best[n] = nc
                    par[n] = c
                    heapq.heappush(h, (nc, st + 1, n))
        return None

    def _step(self, nxt, builtin, builtin_fire):
        if self.fails >= 6:
            return ("wait", 3)
        if self.fails >= 4:
            return builtin_fire
        if self.fails >= 2:
            return builtin
        if nxt in self.burn:
            return ("go", nxt, True)
        return ("go", nxt)

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if res.get("done"):
                self.fails = 0
            else:
                self.fails += 1
                if last[0] in ("pick", "get") and len(last) > 1:
                    k = last[1]
                    self.pickfail[k] = self.pickfail.get(k, 0) + 1
                    if self.pickfail[k] >= 3:
                        self.skip.add(k)

        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500 - tick)
        tcap = tick + ticks_left
        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open") or [])
        burn = set(tuple(c) for c in g.get("burning") or [])
        sf = g.get("safe_rows_from", 11)
        alarm = obs.get("alarm")
        door = set()
        door_open = True
        if isinstance(alarm, dict):
            door = set(tuple(c) for c in (alarm.get("door_cells") or []))
            door_open = bool(alarm.get("door_open", True))
        pas = set(opn)
        if not door_open:
            pas -= door
        door_row = min(c[1] for c in door) if door else 5
        self.pas, self.burn, self.sf, self.door_row = pas, burn, sf, door_row

        # ---- fire speed and predicted arrival per cell
        if burn and self.fire0 is None:
            self.fire0 = list(burn)
            self.t0 = tick
        tpc = 10.0
        if self.fire0 and burn:
            maxd = 0
            for b in burn:
                md = min(_cheb(b, f) for f in self.fire0)
                if md > maxd:
                    maxd = md
            tpc = (tick - self.t0 + 10.0) / (maxd + 1.0)
            tpc = min(max(tpc, 5.0), 60.0)
        floor = opn | door | burn
        fd = {}
        dq = deque()
        for b in burn:
            fd[b] = 0
            dq.append(b)
        while dq:
            c = dq.popleft()
            for dx, dy in N8:
                n = (c[0] + dx, c[1] + dy)
                if n in floor and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)
        eta = {}
        for c, d in fd.items():
            if d == 0:
                eta[c] = tick
            elif c[1] >= sf:
                continue
            else:
                eta[c] = tick + (d - 0.5) * tpc
        self.eta = eta

        robot = obs["robot"]
        pos = tuple(robot["cell"])
        in_safe = bool(robot.get("in_safe")) or pos[1] >= sf
        health = float(obs.get("health", 100) or 0)
        bag = obs.get("bag") or []
        bagv = float(obs.get("bag_value", 0) or 0)
        total = float(obs.get("total_value", 1) or 1)
        items = obs.get("items") or []

        if self.target is not None:
            for it in items:
                if it.get("id") == self.target and it.get("where") != "floor":
                    self.target = None

        if bag and in_safe and not (last and last[0] == "drop" and self.fails >= 2):
            return ("drop",)

        # ---- alarm state
        kind = None
        alarm_on = False
        deadline = INF
        earliest = 0.0
        warning = 30.0
        if isinstance(alarm, dict) and not alarm.get("passed"):
            eff = alarm.get("effect", "door")
            kind = "end" if eff == "end" else "door"
            if kind == "door" and not door_open:
                kind = None
            earliest = float(alarm.get("earliest", 0) or 0)
            warning = float(alarm.get("warning", 30) or 30)
            if alarm.get("on") and alarm.get("deadline") is not None:
                alarm_on = True
                deadline = float(alarm.get("deadline"))

        def alarm_ok(arrival, done, back):
            """back: ticks needed after the pick to be beyond reach of the alarm's effect."""
            if kind is None:
                return True
            if back is None:
                return False
            if alarm_on:
                return done + back + 2 <= deadline
            return self.pt + back + 2 <= max(earliest - arrival, warning)

        # ---- predicted end by burning share
        share = float(obs.get("burning_share", 0) or 0)
        self.end_share = float(obs.get("end_share", self.end_share) or self.end_share)
        self.hist.append((tick, share))
        ref = None
        for (t_, s_) in self.hist:
            if tick - t_ >= 30:
                ref = (t_, s_)
        if ref is None and self.hist and tick - self.hist[0][0] >= 10:
            ref = self.hist[0]
        rate = (share - ref[1]) / float(tick - ref[0]) if ref and tick > ref[0] else 0.0
        rem = max(self.end_share - share, 0.0)
        if rate > 1e-6:
            tend_r = tick + rem / rate
            tend_s = tick + 0.8 * rem / rate
        else:
            tend_r = tend_s = INF
        tend_r = min(tend_r, tcap)
        tend_s = min(tend_s, tcap)

        safe_goal = lambda c: c[1] >= sf
        near_goal = lambda c: c[1] > door_row

        home_now = 0.0
        if bag:
            d0, _, e = self._bfs(pos, tick, False, 0, safe_goal)
            home_now = self.wt * d0[e] + self.dt if e is not None else 200.0

        floor_items = [it for it in items
                       if it.get("where") == "floor" and it.get("id") not in self.skip
                       and float(it.get("value", 0) or 0) > 0.01]

        def value_at(it, done):
            v = float(it.get("value", 0) or 0)
            r = float(it.get("start", v) or v) * self.loss
            ic = tuple(it["cell"])
            if it.get("burning"):
                v -= r * (done - tick)
            else:
                e = eta.get(ic, INF)
                if e < done:
                    v -= r * (done - max(e, tick))
            return max(v, 0.0)

        def back_ticks(r, done, home_t):
            if kind == "door":
                if r[1] > door_row:
                    return 0.0
                cd, _, ce = self._bfs(r, done, False, 0, near_goal)
                if ce is None:
                    return None
                return self.wt * cd[ce]
            return home_t

        def choose(level):
            use_eta = (level == 0)
            dist, par, _ = self._bfs(pos, tick, use_eta, 2)
            best = None
            riskm = 1.0 + 2.0 * share
            for it in floor_items:
                ic = tuple(it["cell"])
                r = None
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        q = (ic[0] + dx, ic[1] + dy)
                        if q in dist and (r is None or dist[q] < dist[r]):
                            r = q
                if r is None:
                    continue
                if r in burn and health <= self.hl * self.pt + 10:
                    continue
                d = dist[r]
                arrival = tick + self.wt * d
                done = arrival + self.pt
                v = value_at(it, done)
                if v < 0.05:
                    continue
                hb = (4.0 + 30.0 * min(1.0, (bagv + v) / total)) if use_eta else 0.0
                hd_, _, he = self._bfs(r, done, use_eta, hb, safe_goal)
                if he is None:
                    continue
                home_t = self.wt * hd_[he] + self.dt
                finish = done + home_t
                lim = (tend_s - 6) if use_eta else (tend_r - 2)
                if finish > lim or finish > tcap - 2:
                    continue
                if not alarm_ok(arrival, done, back_ticks(r, done, home_t)):
                    continue
                m = max(finish - tick - home_now, 4.0)
                if bag and v / max(bagv, 0.1) < m / 400.0 * riskm:
                    continue
                sc = v / m
                if kind == "door" and ic[1] <= door_row:
                    sc *= 2.0
                if it.get("burning") or eta.get(ic, INF) - tick < 60:
                    sc *= 1.3
                if it.get("id") == self.target:
                    sc *= 1.1
                if best is None or sc > best[0]:
                    best = (sc, it, r, par)
            return best

        def act_item(best):
            _, it, r, par = best
            k = it["id"]
            self.target = k
            if r == pos:
                if self.pickfail.get(k, 0) >= 1:
                    return ("get", k, True) if self.pickfail.get(k, 0) >= 2 else ("get", k)
                return ("pick", k)
            p = _path(par, r)
            if len(p) < 2:
                return ("get", k)
            return self._step(p[1], ("get", k), ("get", k, True))

        def go_safe(with_bag):
            for ue in (True, False):
                dist, par, e = self._bfs(pos, tick, ue, 0, safe_goal)
                if e is not None:
                    if e == pos:
                        return ("drop",) if with_bag else ("wait", 5)
                    p = _path(par, e)
                    if with_bag:
                        return self._step(p[1], ("home",), ("home", True))
                    return self._step(p[1], ("go", e), ("go", e, True))
            dj = self._dijk(pos, safe_goal)
            if dj is not None and len(dj[0]) >= 2:
                p = dj[0]
                e = p[-1]
                if with_bag:
                    return self._step(p[1], ("home", True), ("home", True))
                return self._step(p[1], ("go", e, True), ("go", e, True))
            if with_bag:
                return ("home", True)
            return ("wait", 5)

        def wait_safe():
            dist, par, _ = self._bfs(pos, tick, False, 0)
            best = None
            bkey = None
            for c, d in dist.items():
                if c[1] < sf:
                    continue
                key = (min(fd.get(c, 99), 40), -d)
                if bkey is None or key > bkey:
                    bkey, best = key, c
            if best is None or best == pos:
                return ("wait", 5)
            fp = min(fd.get(pos, 99), 40)
            if fp >= 4 and fp >= bkey[0] - 1:
                return ("wait", 5)
            p = _path(par, best)
            if len(p) < 2:
                return ("wait", 5)
            return ("go", p[1])

        # ---- with a bag: keep collecting only under the strict test, else bank
        if bag:
            if kind == "end" and alarm_on and home_now + 3 >= deadline - tick:
                return go_safe(True)
            best = choose(0)
            if best is not None:
                return act_item(best)
            return go_safe(True)

        # ---- empty bag
        best = choose(0)
        if best is None:
            best = choose(1)
        if best is not None:
            return act_item(best)

        # fire-crossing fetch, only with health to spare
        bestf = None
        for it in floor_items:
            ic = tuple(it["cell"])
            goal = (lambda c, ic=ic: _cheb(c, ic) <= 1)
            dj = self._dijk(pos, goal)
            if dj is None:
                continue
            p, st, nb = dj
            r = p[-1]
            arrival = tick + self.wt * st
            done = arrival + self.pt
            dh = self._dijk(r, safe_goal)
            if dh is None:
                continue
            pcost = self.hl * self.pt if r in burn else 0.0
            h_after = health - self.hl * self.wt * (nb + dh[2]) - pcost
            if h_after < 40:
                continue
            home_t = self.wt * dh[1] + self.dt
            finish = done + home_t
            if finish > tend_r - 2 or finish > tcap - 2:
                continue
            if kind == "door" and r[1] <= door_row:
                dc = self._dijk(r, near_goal)
                back = self.wt * dc[1] if dc is not None else None
            elif kind == "end":
                back = home_t
            else:
                back = 0.0
            if not alarm_ok(arrival, done, back):
                continue
            v = value_at(it, done)
            if v < 0.5:
                continue
            sc = v / max(finish - tick, 4.0)
            if bestf is None or sc > bestf[0]:
                bestf = (sc, it, p)
        if bestf is not None:
            _, it, p = bestf
            k = it["id"]
            self.target = k
            if len(p) < 2:
                return ("pick", k) if self.pickfail.get(k, 0) == 0 else ("get", k, True)
            return self._step(p[1], ("get", k, True), ("get", k, True))

        # nothing worth doing now: stay safe, away from fire
        if not in_safe:
            return go_safe(False)
        if floor_items and ticks_left > 15:
            return wait_safe()
        return None
```