The recorded games show four things the new program acts on:

- **Batching pays.** The planner never banks after each pick. It fills the bag across the room and walks home once, which gives 0.83 to 1.0 when nothing goes wrong.
- **Bags are lost on fire crossings.** Every lost bag (rooms 103, 105, 106, 109) came after walking through fire or deep into the far half. The way home then closed behind the robot, or half the floor burned.
- **Fire crossings with an empty bag cost nothing banked.** The loss only comes when the robot carries the load back.

What the program does differently from the reflex:

1. It estimates the fire's front speed from how far the fire has spread since it was first seen. From that it predicts when each cell will catch fire. It also predicts when half the floor will burn.
2. It routes on that prediction, with a safety margin that grows with the bag's value. With a load, it adds an item only if a predicted-safe way home exists after the pick and it can bank before the predicted end.
3. It scores items by value at pick time, divided by the extra time spent, weighted up when the fire is about to reach them.
4. With an empty bag it still tries hard-to-reach items, through fire if needed. With a load and no fire-free way home, it heads home through fire at once.

```python
"""Batching planner-like policy for the fire task.

Each decision:
  - predict when every cell will catch fire (front speed estimated from the fire's spread since first seen)
  - predict when half the floor burns (from the recent growth of the burning area)
  - with a load: add the best item only if, after picking it, a predicted-safe way home exists and the bag can be
    banked before the predicted end; otherwise bank
  - with an empty bag: fetch the best item; if none is predicted safe, still go for reachable ones (nothing banked is
    at risk), and as a last resort cross fire
  - with a load and no fire-free way home: go home through fire immediately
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

    # ------------------------------------------------------------------ entry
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

    # ---------------------------------------------------------------- helpers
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

    # ------------------------------------------------------------------ logic
    def _decide(self, obs):
        now = float(obs.get("tick", 0) or 0)
        costs = obs.get("costs") or self.rules.get("costs") or {}
        step = float(costs.get("ticks_per_cell", 4))
        pick_t = float(costs.get("pick_ticks", 10))
        drop_t = float(costs.get("drop_ticks", 5))
        loss = float(costs.get("item_loss_per_tick", 0.02))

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

        # ---- results of the last command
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
        tpc = 25.0
        if self.origin_dist is not None:
            md = 0
            for c in burning:
                d = self.origin_dist.get(c)
                if d is not None and d > md:
                    md = d
            v = (md + 1.0) / (now - self.origin_tick + 25.0)
            if v > 0:
                tpc = 1.0 / v
        tpc = 0.7 * tpc
        wind = obs.get("wind")
        if wind:
            try:
                tpc /= max(1.0, float(wind.get("strength") or 1.0))
            except Exception:
                pass
        tpc = max(3.0, tpc)

        # ---- predicted fire arrival per cell
        fd = self._bfs(burning, free, N8) if burning else {}
        arrm = {c: now + d * tpc for c, d in fd.items()}

        alarm = obs.get("alarm")
        deadline = now + float(obs.get("ticks_left", 500 - now) or 0) - 3
        if alarm and alarm.get("deadline") is not None and not alarm.get("passed"):
            dl_door = float(alarm["deadline"])
            for c in alarm.get("door_cells") or []:
                c = tuple(c)
                arrm[c] = min(arrm.get(c, INF), dl_door)
            if alarm.get("effect") == "end":
                deadline = min(deadline, dl_door - 3)

        # ---- predicted end by burnt share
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

        slack = slack_for(bag_value)
        _, dmap = self._dij(robot, now, arrm, free, step, slack)
        t_h, _ = self._dij(robot, now, arrm, free, step, slack, goal=is_home)

        # ---- with a load: is the way home threatened?
        if bag:
            if home_env is None:
                return home_cmd()
            if t_h is None:
                return ("home",)
            if t_h + drop_t > deadline:
                return ("home",)
        h_now_rel = (t_h - now) if t_h is not None else float(home_env or 0)

        floor_items = [it for it in obs.get("items", [])
                       if it.get("where") == "floor" and float(it.get("value", 0)) > 0]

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

        if now < deadline - 30 and health >= 40:
            cand = [it for it in floor_items if it["id"] not in self.no_fire]
            if cand:
                rx, ry = robot

                def key(it):
                    far = abs(it["cell"][0] - rx) + abs(it["cell"][1] - ry)
                    return (val_at(it, now + step * far + pick_t), -far)
                it = max(cand, key=key)
                if key(it)[0] > 0:
                    return ("get", it["id"], True)
        return None
```