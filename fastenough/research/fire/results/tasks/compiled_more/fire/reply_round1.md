The recorded games show four problems, and the program addresses each one:

- **Full bags were lost.** In rooms 102, 103 and 109, health ran out mid-room with an unbanked bag, scoring 0. With a bag, the program now banks as soon as the fire could close the way home within a safety margin. That margin grows with the bag's value. It also banks on any step into the safe strip.
- **Late trips were cut off.** Rooms 100 and 108 lost their last item because the episode ended (half the floor burned) mid-trip. The program now estimates that end time from the recent burn rate and the 500-tick cap. It only starts a trip if the round trip finishes in time.
- **Standing in fire.** In room 109 the robot stood in fire. Now, if the robot is in fire with an empty bag, it steps out at once. With a bag, it heads home and crosses fire if it must.
- **Crossing fire was all or nothing.** Crossing paid off in rooms 105 and 108 but nearly killed the robot in room 106. The program now plans crossings itself and counts the burning cells there and back. It crosses only with an empty bag, at most 4 burning cells, and enough health left over.

How the program chooses what to fetch:

- It ranks items by value per tick, counting the walk home.
- Items the fire will reach soon get a bonus.
- It skips items that will be worth little by the time the robot arrives.
- The fire's spread speed (ticks per cell) is measured from the game itself.

```python
"""Fire-task program: greedy value-per-tick fetching with explicit fire-front and episode-end safety checks."""

import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.cross_skip = set()  # fire-crossing gets that failed
        self.zero_fails = 0
        self.hist = []
        self.fire0 = None
        self.t0 = None
        self.d0 = None

    # ------------------------------------------------------------------ helpers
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
        """Lexicographic (burning cells crossed, steps). reverse=True: distances TO the starts."""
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

    # ------------------------------------------------------------------ entry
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

    def _decide(self, obs):
        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        iloss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        # ---- failures of the last command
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

        # ---- fire spread speed (ticks per cell), measured
        if burning and self.fire0 is None:
            self.fire0 = set(burning)
            self.t0 = tick
            self.d0 = self._bfs8(self.fire0, walls, nx, ny)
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

        # ---- when will the episode end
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
                t_end = min(t_end, (end_share - share) / rate / 1.3)

        # ---- alarm (version 2)
        door_limit = INF
        door_row = 5
        al = obs.get("alarm")
        if al:
            dc = al.get("door_cells")
            if dc:
                try:
                    door_row = int(dc[0][1])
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
                if t_get + th + 8 > t_end:
                    continue
                if m.get(c, -INF) - t_get < margin:
                    continue
                if cell[1] < door_row and door_limit < INF:
                    if t_get + hf * tpc * max(0, door_row + 1 - c[1]) + 6 > door_limit:
                        continue
                fdi = fd.get(cell, INF)
                if it.get("burning"):
                    v_arr = v - iloss * start * t_get
                else:
                    v_arr = v - iloss * start * max(0.0, t_get - fdi * Te)
                if v_arr <= 0.02 * start:
                    continue
                score = v_arr / (t_get + 0.5 * th + 5)
                if not it.get("burning") and fdi * Te < 60:
                    score *= 1.3
                if score > bscore:
                    best, bscore = k, score
            return best

        def best_crossing():
            best, bscore = None, 0.0
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it["id"]
                v = it.get("value") or 0.0
                start = it.get("start") or v
                if v <= 0 or k in self.cross_skip:
                    continue
                cell = tuple(it["cell"])
                rc = [c for c in reach_cells(cell) if c in HB]
                if not rc:
                    continue
                c = min(rc, key=lambda x: (RB[x][0] + HB[x][0], RB[x][1] + HB[x][1]))
                bg, bb = RB[c][0], HB[c][0]
                nb = bg + bb
                if nb > 4:
                    continue
                need_h = hloss * tpc * (nb + 2)
                if health - need_h < 30:
                    continue
                hf = p_slow if it.get("kind") == "person" else 1.0
                t = tpc * RB[c][1] + pick_t + hf * tpc * HB[c][1] + drop_t
                if t + 10 > t_end:
                    continue
                t_go = tpc * RB[c][1] + pick_t
                if it.get("burning"):
                    v_arr = v - iloss * start * t_go
                else:
                    v_arr = v - iloss * start * max(0.0, t_go - fd.get(cell, INF) * Te)
                if v_arr < max(1.0, 0.04 * total):
                    continue
                score = v_arr / (t + 5) / (1.0 + 0.5 * nb)
                if score > bscore:
                    best, bscore = k, score
            return best

        # ---------------------------------------------------------- with a bag
        if bag:
            if in_safe:
                return ("drop",)
            if not home_ff:
                return ("home", True)
            if carrying_person or in_fire:
                return ("home",)
            need = 12 + 60.0 * bv / total
            if m.get(r, -INF) < need:
                return ("home",)
            if home_obs["ticks"] + 10 > t_end:
                return ("home",)
            if r[1] < door_row and door_limit < INF:
                if door_limit - (tpc * (door_row + 1 - r[1]) + 8) < 20:
                    return ("home",)
            k = best_fire_free(need, True)
            if k is None:
                return ("home",)
            return ("get", k)

        # ---------------------------------------------------------- empty bag
        if in_fire:
            cands = [c for c in RB if c not in burning and c != r]
            if cands:
                tgt = min(cands, key=lambda c: (RB[c][0], RB[c][1], -c[1]))
                return ("go", tgt, True)
        k = best_fire_free(0.0, False)
        if k is not None:
            return ("get", k)
        k = best_crossing()
        if k is not None:
            return ("get", k, True)
        return None
```