The recorded games point to four changes:

- **Deaths after banking cost little.** Room 110 died after crossing fire, but the earlier load was already banked, so only the bag was lost. The 6 deaths came from blind fire crossings ("get k True" then "home True"), mostly made with no health accounting.
- **The planner gathers everything in one trip and banks once.** It banks early only when the way home is closing (room 103). Batching was the main gain over the reflex, so this program keeps it.
- **Fire crossings now have a health budget.** The program finds the route with the fewest burning cells there and back, using the present fire plus a forecast of its spread. A crossing is planned only if about 8 health per burning cell, plus a margin, fits the health left. Among crossings that fit, it prefers cheap, valuable ones.
- **When trapped with a load, it grabs only what is close.** It adds an item only if it is within reach or very near, and only if the health budget for the burning route home still allows it. Otherwise it goes home at once.
- **An empty bag still takes a gamble.** Dying with nothing carried loses nothing banked, so it still tries a fire crossing as a last resort. It now picks the one that crosses the fewest burning cells, not simply the most valuable.
- **Kept from before:** fire-front prediction, the predicted end of the episode, urgency for items about to burn, and the glass, people and alarm handling.

```python
"""Batching policy for the fire task, round 2.

- predict when each cell will catch fire (front speed from the spread since first seen) and when half the floor burns
- with a load: add the best item only if a predicted-safe way home exists after picking it, else bank
- trapped with a load (no fire-free way home): pick things in reach or very near if the health budget for the
  burning way home allows, then go home through fire
- empty bag: fetch the best item by a fire-free route; otherwise cross fire only on the trip (there and back)
  whose counted burning cells fit the health left; as a last resort, the cheapest crossing
"""

import math
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.origin = None
        self.origin_tick = 0
        self.origin_dist = None
        self.hist = []
        self.no_safe = set()
        self.no_fire = set()
        self.fails = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            best = None
            for it in obs.get("items", []):
                if (it.get("where") == "floor" and it.get("value", 0) > 0
                        and it.get("ticks_to_get") is not None and it.get("id") not in self.no_safe):
                    if best is None or it["value"] > best["value"]:
                        best = it
            if best is not None:
                return ("get", best["id"])
        except Exception:
            pass
        return None

    @staticmethod
    def _bfs(sources, free, nbrs):
        dist = {}
        dq = deque()
        for s in sources:
            if s not in dist:
                dist[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            d = dist[c] + 1
            for di, dj in nbrs:
                n = (c[0] + di, c[1] + dj)
                if n not in dist and free(n):
                    dist[n] = d
                    dq.append(n)
        return dist

    @staticmethod
    def _dij(start, t0, arrm, free, step, slack, goal=None):
        dist = {start: t0}
        h = [(t0, start)]
        while h:
            t, c = heapq.heappop(h)
            if t > dist.get(c, INF):
                continue
            if goal is not None and goal(c):
                return t, dist
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if not free(n):
                    continue
                tn = t + step
                if arrm.get(n, INF) <= tn + slack:
                    continue
                if tn < dist.get(n, INF):
                    dist[n] = tn
                    heapq.heappush(h, (tn, n))
        return None, dist

    @staticmethod
    def _burn_dij(start, t0, burning, arr, free, step, goal):
        """Route minimising (burning cells entered, time). Returns (burn, t, cell) or None."""
        best = {start: (0, t0)}
        h = [(0, t0, start)]
        while h:
            b, t, c = heapq.heappop(h)
            if best.get(c, (INF, INF)) < (b, t):
                continue
            if goal(c):
                return b, t, c
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if not free(n):
                    continue
                tn = t + step
                bn = b + (1 if (n in burning or arr.get(n, INF) <= tn) else 0)
                if (bn, tn) < best.get(n, (INF, INF)):
                    best[n] = (bn, tn)
                    heapq.heappush(h, (bn, tn, n))
        return None

    def _decide(self, obs):
        now = float(obs.get("tick", 0) or 0)
        costs = obs.get("costs") or self.rules.get("costs") or {}
        step = float(costs.get("ticks_per_cell", 4))
        pick_t = float(costs.get("pick_ticks", 10))
        drop_t = float(costs.get("drop_ticks", 5))
        loss = float(costs.get("item_loss_per_tick", 0.02))
        hloss = float(costs.get("health_loss_per_tick", 2.0))
        hcell = hloss * step

        grid = obs["grid"]
        nx, ny = int(grid["nx"]), int(grid["ny"])
        safe_from = grid.get("safe_rows_from", 11)
        walls = set(tuple(c) for c in (grid.get("walls") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))

        def free(c):
            return 0 <= c[0] < nx and 0 <= c[1] < ny and c not in walls

        def is_home(c):
            return c[1] >= safe_from

        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value") or 0.0)
        total = float(obs.get("total_value") or self.rules.get("total_value") or 1.0) or 1.0
        robot = tuple(obs["robot"]["cell"])
        health = float(obs.get("health", 100) or 0)
        home_info = obs.get("home") or {}
        home_env = home_info.get("ticks")
        glass = obs.get("glass")
        people = obs.get("people") or {}

        last, res = obs.get("last_command"), obs.get("last_result")
        failed_home_fire = False
        if last and res is not None and not res.get("done"):
            self.fails += 1
            kind = last[0]
            if kind == "get" and len(last) > 1:
                k = last[1]
                self.no_safe.add(k)
                if len(last) > 2 and last[2] is True:
                    self.no_fire.add(k)
            if kind == "pick" and len(last) > 1:
                self.no_safe.add(last[1])
            if kind == "home" and len(last) > 1 and last[1] is True:
                failed_home_fire = True
        else:
            self.fails = 0

        def home_cmd():
            if home_env is not None:
                return ("home",)
            if glass and glass.get("home_over_glass") is not None:
                return ("home", "glass")
            if failed_home_fire:
                return None
            return ("home", True)

        if self.fails > 8:
            return home_cmd() if bag else None

        if bag and people.get("with_robot"):
            return home_cmd()

        # ---- fire speed
        if self.origin is None and burning:
            self.origin = set(burning)
            self.origin_tick = now
            self.origin_dist = self._bfs(self.origin, free, N8)
        cnt = len(burning)
        self.hist.append((now, cnt))
        tpc_raw = 25.0
        if self.origin_dist is not None:
            md = 0
            for c in burning:
                d = self.origin_dist.get(c)
                if d is not None and d > md:
                    md = d
            v = (md + 1.0) / (now - self.origin_tick + 25.0)
            if v > 0:
                tpc_raw = 1.0 / v
        wind = obs.get("wind")
        if wind:
            try:
                tpc_raw /= max(1.0, float(wind.get("strength") or 1.0))
            except Exception:
                pass
        tpc = max(3.0, 0.7 * tpc_raw)
        tpc_real = max(4.0, tpc_raw)

        fd = self._bfs(burning, free, N8) if burning else {}
        arrm = {c: now + d * tpc for c, d in fd.items()}
        arr_real = {c: now + d * tpc_real for c, d in fd.items()}

        alarm = obs.get("alarm")
        deadline = now + float(obs.get("ticks_left", 500 - now) or 0) - 3
        if alarm and alarm.get("deadline") is not None and not alarm.get("passed"):
            dl_door = float(alarm["deadline"])
            for c in alarm.get("door_cells") or []:
                c = tuple(c)
                arrm[c] = min(arrm.get(c, INF), dl_door)
            if alarm.get("effect") == "end":
                deadline = min(deadline, dl_door - 3)

        share = float(obs.get("burning_share") or 0.0)
        end_share = float(obs.get("end_share") or 0.5)
        if share > 0.02 and cnt > 0:
            floor_n = cnt / share
        else:
            floor_n = float(nx * ny - len(walls))
        target = end_share * floor_n
        old = None
        for t, c in self.hist:
            if t <= now - 40:
                old = (t, c)
        if old is None and self.hist:
            old = self.hist[0]
        rate = 0.0
        if old is not None and now > old[0]:
            rate = (cnt - old[1]) / (now - old[0])
        if burning:
            rate = max(rate, cnt / (now - self.origin_tick + 30.0))
        if rate > 1e-6:
            end_pred = now + max(0.0, target - cnt) / (2.2 * rate)
            deadline = min(deadline, end_pred - 12)

        def slack_for(bv):
            return 4.0 + 10.0 * min(1.0, bv / (0.3 * total))

        def val_at(it, t):
            v = float(it.get("value", 0))
            s = float(it.get("start", v))
            if it.get("burning"):
                v -= loss * s * max(0.0, t - now)
            else:
                a = arrm.get(tuple(it["cell"]), INF)
                if a < t:
                    v -= loss * s * (t - a)
            return max(0.0, v)

        def near_goal(ic):
            return lambda c: abs(c[0] - ic[0]) <= 1 and abs(c[1] - ic[1]) <= 1

        floor_items = [it for it in obs.get("items", [])
                       if it.get("where") == "floor" and float(it.get("value", 0)) > 0]

        # ---- trapped with a load: no fire-free way home
        if bag and home_env is None:
            if glass and glass.get("home_over_glass") is not None:
                return ("home", "glass")
            hb = self._burn_dij(robot, now, burning, arr_real, free, step, is_home)
            if hb is None:
                return home_cmd()
            budget = health - 12.0
            best, bsc = None, 0.0
            for it in floor_items:
                if it["id"] in self.no_safe or it.get("kind") == "person":
                    continue
                ic = tuple(it["cell"])
                tg = it.get("ticks_to_get")
                if abs(ic[0] - robot[0]) <= 1 and abs(ic[1] - robot[1]) <= 1:
                    tg, cmd = pick_t, ("pick", it["id"])
                elif tg is not None and float(tg) <= 2 * step + pick_t:
                    tg, cmd = float(tg), ("get", it["id"])
                else:
                    continue
                tp = now + tg
                r = self._burn_dij(robot, tp, burning, arr_real, free, step, is_home)
                if r is None:
                    continue
                need = hcell * r[0] * 1.3 + (8.0 if robot in burning else 0.0)
                if need > budget or r[1] + drop_t > deadline + 10:
                    continue
                g = val_at(it, tp)
                if g > bsc:
                    best, bsc = cmd, g
            if best is not None:
                return best
            return home_cmd()

        slack = slack_for(bag_value)
        _, dmap = self._dij(robot, now, arrm, free, step, slack)
        t_h, _ = self._dij(robot, now, arrm, free, step, slack, goal=is_home)

        if bag:
            if t_h is None:
                return ("home",)
            if t_h + drop_t > deadline:
                return ("home",)
        h_now_rel = (t_h - now) if t_h is not None else float(home_env or 0)

        def route_kind(it):
            if it.get("ticks_to_get") is not None:
                return "plain"
            og = it.get("over_glass")
            if glass and og is not None and og.get("cells_away") is not None:
                return "glass"
            return None

        # ---- best item with a predicted safe return
        best, best_score, best_kind = None, -1.0, None
        for it in floor_items:
            k = it["id"]
            if k in self.no_safe:
                continue
            rk = route_kind(it)
            if rk is None:
                continue
            is_person = it.get("kind") == "person"
            if is_person and bag:
                continue
            ic = tuple(it["cell"])
            tbest = INF
            pc = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (ic[0] + di, ic[1] + dj)
                    t = dmap.get(n)
                    if t is not None and t < tbest:
                        tbest, pc = t, n
            if pc is None:
                continue
            ptime = float(people.get("help_up_ticks", pick_t)) if is_person else pick_t
            tp = tbest + ptime
            g = val_at(it, tp)
            if g <= 1e-6:
                continue
            hstep = step * float(people.get("slow", 1.0) or 1.0) if is_person else step
            th, _ = self._dij(pc, tp, arrm, free, hstep, slack_for(bag_value + g), goal=is_home)
            if th is None or th + drop_t > deadline:
                continue
            dl = arrm.get(ic, INF)
            urg = 1.0
            if dl < INF:
                urg += 1.5 * math.exp(-max(0.0, dl - tp) / 80.0)
            extra = (tp - now) + 0.5 * max(0.0, (th - tp) - h_now_rel)
            score = g * urg / max(1.0, extra)
            if score > best_score:
                best, best_score, best_kind = it, score, rk

        if best is not None:
            if best_kind == "glass":
                return ("get", best["id"], "glass")
            return ("get", best["id"])

        if bag:
            return home_cmd()

        # ---- empty bag: nothing banked is at risk
        if now < deadline - 20:
            cand = [it for it in floor_items if it["id"] not in self.no_safe and route_kind(it) is not None]
            if cand:
                def sc(it):
                    t = it.get("ticks_to_get")
                    if t is None:
                        og = it.get("over_glass") or {}
                        t = step * float(og.get("cells_away") or 10) + pick_t
                    return val_at(it, now + float(t)) / (float(t) + 10.0)
                it = max(cand, key=sc)
                if sc(it) > 0:
                    if route_kind(it) == "glass":
                        return ("get", it["id"], "glass")
                    return ("get", it["id"])

        # ---- crossing fire with a health budget
        if now < deadline - 30:
            cand = [it for it in floor_items if it["id"] not in self.no_fire and it.get("kind") != "person"]
            ok_best, ok_sc = None, 0.0
            risk_best, risk_key = None, None
            for it in cand:
                ic = tuple(it["cell"])
                r1 = self._burn_dij(robot, now, burning, arr_real, free, step, near_goal(ic))
                if r1 is None:
                    continue
                tp = r1[1] + pick_t
                g = val_at(it, tp)
                if g <= 1e-6:
                    continue
                r2 = self._burn_dij(r1[2], tp, burning, arr_real, free, step, is_home)
                if r2 is None:
                    continue
                burns = r1[0] + r2[0]
                need = hcell * burns * 1.3 + 12.0
                tend = r2[1] + drop_t
                if need <= health and tend <= deadline + 5:
                    s = g / max(1.0, tend - now)
                    if s > ok_sc:
                        ok_best, ok_sc = it, s
                key = (burns, -g)
                if risk_key is None or key < risk_key:
                    risk_best, risk_key = it, key
            if ok_best is not None:
                return ("get", ok_best["id"], True)
            if risk_best is not None and health >= 40:
                return ("get", risk_best["id"], True)
        return None
```