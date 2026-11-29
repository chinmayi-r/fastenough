**What the games show, and what changes:**
1. Bags were lost when the episode hit 50 % burnt while carrying (rooms 113 and 118, and slow-agent rooms 104 and 107). A straight-line forecast of the burnt share was too optimistic because the fire speeds up. The program now also uses a growth model where the burnt area grows with the square of time (share ∝ t²), and takes the earlier of the two end times.
2. Late trips through fire (`get k True`) ended with the robot still carrying or dying. Crossings now need fewer burning cells, more health left over and a larger time margin, and they stop late in the episode.
3. Nearby cheap items sometimes beat far valuable ones that then burned (room 118). Scoring now adds the value an item would lose by being left for later, and adds a fixed cost per trip so tiny nearby items stop winning.
4. With a bag, the safety margins (time and fire-front) grow with how valuable the bag is.
5. Once everything worth doing is banked, it stops. Dying with an empty bag loses nothing, so it no longer walks through fire for small gains.
6. Kept from the last round: fire-free home routes with a "latest safe time" check on each cell, multi-pick trips, the alarm handling, and the try/except fallback.

```python
"""Fire-task program, round 2: value-aware multi-pick trips, a conservative forecast of the episode end, stricter fire crossing."""

import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.cross_skip = set()
        self.zero_fails = 0
        self.hist = []
        self.fire0 = None
        self.t0 = None
        self.d0 = None
        self.fire_seen = None

    @staticmethod
    def _bfs8(sources, walls, nx, ny):
        d = {}
        q = deque()
        for s in sources:
            if s not in d:
                d[s] = 0
                q.append(s)
        while q:
            c = q.popleft()
            dc = d[c] + 1
            for di, dj in N8:
                n = (c[0] + di, c[1] + dj)
                if n in d or n in walls or not (0 <= n[0] < nx and 0 <= n[1] < ny):
                    continue
                d[n] = dc
                q.append(n)
        return d

    @staticmethod
    def _dij(starts, open_, burning, reverse):
        best, par, order = {}, {}, []
        h = []
        cnt = 0
        for s in starts:
            heapq.heappush(h, (0, 0, cnt, s, None))
            cnt += 1
        while h:
            b, st, _, c, p = heapq.heappop(h)
            if c in best:
                continue
            best[c] = (b, st)
            par[c] = p
            order.append(c)
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in best or n not in open_:
                    continue
                if reverse:
                    add = 1 if c in burning else 0
                else:
                    add = 1 if n in burning else 0
                cnt += 1
                heapq.heappush(h, (b + add, st + 1, cnt, n, c))
        return best, par, order

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        iloss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if not res.get("done"):
                if last[0] == "get" and len(last) > 1:
                    if any(x is True for x in last[2:]):
                        self.cross_skip.add(last[1])
                    else:
                        self.skip.add(last[1])
                if (res.get("ticks") or 0) == 0:
                    self.zero_fails += 1
                else:
                    self.zero_fails = 0
            else:
                self.zero_fails = 0
        if self.zero_fails >= 4:
            self.zero_fails = 0
            return ("wait", 5)

        tick = obs.get("tick", 0)
        ticks_left = obs.get("ticks_left", 500 - tick)
        g = obs["grid"]
        nx, ny = g["nx"], g["ny"]
        safe_from = g.get("safe_rows_from", 11)
        walls = set(tuple(c) for c in g.get("walls", []))
        open_ = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        robot = obs["robot"]
        r = tuple(robot["cell"])
        open_.add(r)
        health = obs.get("health", 100)
        in_fire = bool(robot.get("in_fire")) or r in burning
        in_safe = bool(robot.get("in_safe")) or r[1] >= safe_from
        bag = obs.get("bag") or []
        bv = obs.get("bag_value") or 0.0
        total = obs.get("total_value") or self.rules.get("total_value") or 1.0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        glass_task = obs.get("task") == "glass"

        # ---- fire speed
        if burning and self.fire0 is None:
            self.fire0 = set(burning)
            self.t0 = tick
            self.d0 = self._bfs8(self.fire0, walls, nx, ny)
        if burning and self.fire_seen is None:
            self.fire_seen = tick
        T = 10.0
        if self.fire0 is not None:
            R = 0
            for c in burning:
                dc = self.d0.get(c)
                if dc is not None and dc > R:
                    R = dc
            el = tick - self.t0
            if R >= 1 and el > 0:
                T = max(5.0, min(25.0, el / (R + 0.5)))
        Te = 0.85 * T
        fd = self._bfs8(burning, walls, nx, ny) if burning else {}

        # ---- episode end forecast (linear and quadratic, take the earlier)
        self.hist.append((tick, share))
        t_end = float(ticks_left)
        ref = None
        for (t, s) in self.hist:
            if t >= tick - 80 and tick - t >= 15:
                ref = (t, s)
                break
        if ref is not None:
            rate = (share - ref[1]) / max(1, tick - ref[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate / 1.25)
        if self.fire_seen is not None and share >= 0.05 and share < end_share:
            el = tick - self.fire_seen + 8
            tq = el * ((end_share / share) ** 0.5 - 1.0)
            t_end = min(t_end, tq)
        t_end = max(0.0, t_end)

        # ---- alarm
        door_limit = INF
        door_row = 5
        al = obs.get("alarm")
        if al:
            dcs = al.get("door_cells")
            if dcs:
                try:
                    door_row = int(dcs[0][1])
                except Exception:
                    pass
            if al.get("door_open", True) and not al.get("passed"):
                if al.get("on") and al.get("ticks_to_deadline") is not None:
                    lim = al["ticks_to_deadline"]
                else:
                    lim = max((al.get("earliest") or 0) - tick, al.get("warning") or 0)
                if al.get("effect") == "end":
                    t_end = min(t_end, lim)
                else:
                    door_limit = lim

        # ---- routes
        RB, _, _ = self._dij([r], open_, burning, False)
        safe_cells = [c for c in open_ if c[1] >= safe_from]
        HB, HP, horder = self._dij(safe_cells, open_, burning, True)
        m = {}
        for c in horder:
            b, st = HB[c]
            if b > 0:
                continue
            p = HP[c]
            fdt = fd.get(c, INF) * Te
            if p is None:
                m[c] = 0.0 if c in burning else INF
            else:
                mp = m.get(p)
                if mp is None:
                    continue
                m[c] = min(fdt, mp - tpc)

        people = obs.get("people")
        carrying_person = bool(people and people.get("with_robot"))
        p_slow = (people.get("slow") or 1.0) if people else 1.0
        home_obs = obs.get("home") or {}
        home_ff = home_obs.get("ticks") is not None
        items = obs.get("items") or []
        bag_frac = bv / total if total else 0.0

        def reach_cells(cell):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (cell[0] + di, cell[1] + dj)
                    if c in open_ and c in RB:
                        out.append(c)
            return out

        def best_fire_free(margin, with_bag):
            best, bscore = None, 0.0
            extra_t = 40.0 * bag_frac if with_bag else 0.0
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it["id"]
                v = it.get("value") or 0.0
                start = it.get("start") or v
                if v <= 0 or k in self.skip:
                    continue
                person = it.get("kind") == "person"
                if person and with_bag:
                    continue
                t_get = it.get("ticks_to_get")
                if t_get is None:
                    continue
                cell = tuple(it["cell"])
                rc = [c for c in reach_cells(cell) if RB[c][0] == 0]
                if rc:
                    c = min(rc, key=lambda x: (RB[x][1], HB.get(x, (9, 999))[1]))
                elif cell in open_:
                    c = cell
                else:
                    continue
                if c not in HB or HB[c][0] > 0:
                    continue
                hf = p_slow if person else 1.0
                th = hf * tpc * HB[c][1] + drop_t
                if t_get + th + 10 + extra_t > t_end:
                    continue
                if m.get(c, -INF) - t_get < margin:
                    continue
                if cell[1] < door_row and door_limit < INF:
                    if t_get + hf * tpc * max(0, door_row + 1 - c[1]) + 8 > door_limit:
                        continue
                fdi = fd.get(cell, INF)
                if it.get("burning"):
                    v_arr = v - iloss * start * t_get
                    v_late = v - iloss * start * (t_get + 80)
                else:
                    v_arr = v - iloss * start * max(0.0, t_get - fdi * Te)
                    v_late = v - iloss * start * max(0.0, t_get + 80 - fdi * Te)
                    # unreachable later if fire will cover it
                    if fdi * Te < t_get + 80:
                        v_late = min(v_late, 0.3 * v)
                if v_arr <= 0.02 * start:
                    continue
                urgency = max(0.0, v_arr - max(0.0, v_late))
                score = (v_arr + 0.6 * urgency) / (t_get + 0.5 * th + 20)
                if score > bscore:
                    best, bscore = k, score
            return best

        def best_crossing():
            best, bscore = None, 0.0
            if t_end < 60:
                return None
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it["id"]
                v = it.get("value") or 0.0
                start = it.get("start") or v
                if v <= 0 or k in self.cross_skip:
                    continue
                if it.get("kind") == "person":
                    hf = p_slow
                else:
                    hf = 1.0
                cell = tuple(it["cell"])
                rc = [c for c in reach_cells(cell) if c in HB]
                if not rc:
                    continue
                c = min(rc, key=lambda x: (RB[x][0] + HB[x][0], RB[x][1] + HB[x][1]))
                bg, bb = RB[c][0], HB[c][0]
                nb = bg + bb
                if nb > 3:
                    continue
                need_h = hloss * (tpc * (nb + 3) * max(1.0, hf) + (pick_t if c in burning else 0))
                if health - need_h < 35:
                    continue
                t = tpc * RB[c][1] + pick_t + hf * tpc * HB[c][1] + drop_t
                if t + 25 > t_end:
                    continue
                t_go = tpc * RB[c][1] + pick_t
                if it.get("burning"):
                    v_arr = v - iloss * start * t_go
                else:
                    v_arr = v - iloss * start * max(0.0, t_go - fd.get(cell, INF) * Te)
                if v_arr < max(1.0, 0.05 * total):
                    continue
                score = v_arr / (t + 10) / (1.0 + 0.6 * nb)
                if score > bscore:
                    best, bscore = k, score
            return best

        # ---------------------------------------------------------- with a bag
        if bag:
            if in_safe:
                return ("drop",)
            if not home_ff:
                if glass_task:
                    return ("home", True, "glass")
                return ("home", True)
            if carrying_person or in_fire:
                return ("home",)
            need = 15 + 70.0 * bag_frac
            if m.get(r, -INF) < need:
                return ("home",)
            if home_obs["ticks"] + 15 + 40.0 * bag_frac > t_end:
                return ("home",)
            if r[1] < door_row and door_limit < INF:
                if door_limit - (tpc * (door_row + 1 - r[1]) + 8) < 25:
                    return ("home",)
            k = best_fire_free(need, True)
            if k is None:
                return ("home",)
            return ("get", k)

        # ---------------------------------------------------------- empty bag
        k = best_fire_free(0.0, False)
        if k is None:
            k2 = best_crossing()
        else:
            k2 = None
        if k is None and k2 is None:
            return None
        if in_fire:
            cands = [c for c in RB if c not in burning and c != r]
            if cands:
                tgt = min(cands, key=lambda c: (RB[c][0], RB[c][1], -fd.get(c, 0)))
                return ("go", tgt, True)
        if k is not None:
            return ("get", k)
        return ("get", k2, True)
```