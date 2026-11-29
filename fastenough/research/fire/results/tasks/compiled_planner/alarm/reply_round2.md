The previous program often banked once and then stopped. When no candidate passed its strict checks, it returned None, which ends the program's part in the episode for good. Rooms 115, 116, 118 and 119 lost to the reflex this way, ending at ticks 59 to 111 with items still on the floor.

The planner's games show three things worth keeping:
- It gathers several items per trip, starting on the far side.
- It banks before the alarm window.
- It crosses fire only rarely.

The planner also wasted turns by repeating a failed fire crossing. The skip set already prevents that, and now covers fire-crossing gets too.

What this version changes:
1. It never stops while value is left on the floor. If nothing is worth fetching, it waits, or first steps to the safe strip if it is outside it. Waiting lets the alarm resolve, so near-side items become risk-free.
2. If nothing passes the strict check, it falls back to a looser rule close to the reflex. That rule needs a fire-free route there, home in time, and alarm risk below 0.35. It ignores the predicted-fire check, which was the most over-cautious filter.
3. It keeps the alarm-risk model, which assumes the robot reacts to the alarm only after the current get finishes. It still banks when the alarm puts the bag at risk, and crosses fire only rarely.
4. A failed `go` is not retried in a loop.

```python
"""Alarm-task program, round 2: gather several items per trip, bank before the doorway may shut; never quit early
(wait or retreat instead of returning None); a reflex-like relaxed fallback when strict checks reject everything."""

import heapq
from collections import deque

N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
N4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]
BIG = 10 ** 6
FIRE_T = 10.0
PART_ROW = 5
MARGIN = 6


def _bfs(sources, passable, nbrs):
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
            if n in passable and n not in dist:
                dist[n] = d
                dq.append(n)
    return dist


def _fire_dij(sources, open_set, burning):
    dist = {}
    heap = []
    for s in sources:
        k = 1000 if (s in burning) else 0
        if s not in dist or dist[s] > k:
            dist[s] = k
            heapq.heappush(heap, (k, s))
    while heap:
        k, c = heapq.heappop(heap)
        if dist.get(c, BIG) < k:
            continue
        for di, dj in N8:
            n = (c[0] + di, c[1] + dj)
            if n not in open_set:
                continue
            nk = k + 1 + (1000 if n in burning else 0)
            if nk < dist.get(n, BIG):
                dist[n] = nk
                heapq.heappush(heap, (nk, n))
    return dist


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.hist = []

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                last, res = obs.get("last_command"), obs.get("last_result")
                if last and last[0] == "home" and res is not None and not res.get("done", True):
                    return ("wait", 10)
                if obs.get("bag") and obs.get("home") and obs["home"].get("ticks") is not None:
                    return ("home",)
            except Exception:
                pass
            return ("wait", 10)

    def _decide(self, obs):
        tick = obs["tick"]
        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        iloss = costs.get("item_loss_per_tick", 0.02)
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is not None and ticks_left <= 0:
            return None

        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value") or 0.0
        rob = obs["robot"]
        robot = tuple(rob["cell"])

        # ---- last result ----
        last, res = obs.get("last_command"), obs.get("last_result")
        last_go_failed = False
        if last and res is not None and not res.get("done", True):
            if last[0] == "get" and len(last) > 1:
                self.skip.add(last[1])
            elif last[0] == "go":
                last_go_failed = True
            elif last[0] == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return ("wait", 10)
                    return ("home", True)

        if bag and rob.get("in_safe"):
            return ("drop",)

        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))

        # ---- alarm ----
        alarm = obs.get("alarm")
        has_alarm = isinstance(alarm, dict)
        door_open = True
        on = False
        deadline = None
        E, L, W = 100, 300, 30
        effect_end = False
        passed = False
        if has_alarm:
            door_open = bool(alarm.get("door_open", True))
            on = bool(alarm.get("on"))
            deadline = alarm.get("deadline")
            E = alarm.get("earliest") if alarm.get("earliest") is not None else E
            L = alarm.get("latest") if alarm.get("latest") is not None else L
            W = alarm.get("warning") if alarm.get("warning") is not None else W
            effect_end = alarm.get("effect") == "end"
            passed = bool(alarm.get("passed"))
            if not door_open:
                for c in alarm.get("door_cells") or []:
                    open_set.discard(tuple(c))

        passable = open_set - burning
        passable_r = passable | {robot}

        # ---- time limits ----
        share = obs.get("burning_share") or 0.0
        end_share = obs.get("end_share") or 0.5
        self.hist.append((tick, share))
        t0, s0 = self.hist[0]
        for (t, s) in self.hist:
            if t >= tick - 60:
                t0, s0 = t, s
                break
        r_avg = share / max(tick, 1)
        r = (share - s0) / (tick - t0) if tick - t0 >= 20 else r_avg
        r_eff = 1.5 * max(r, r_avg)
        t_end = tick + (end_share - share) / r_eff if r_eff > 1e-9 else 10 ** 4
        limit = min(tick + ticks_left, t_end) - 8
        if has_alarm and effect_end and on and deadline is not None:
            limit = min(limit, deadline - 2)

        # ---- fields ----
        robot_dist = _bfs([robot], passable_r, N8)
        home_src = [c for c in passable if c[1] >= safe_from]
        home_dist = _bfs(home_src, passable_r, N8)
        near_src = [c for c in passable if c[1] >= PART_ROW + 1]
        near_dist = _bfs(near_src, passable_r, N8)
        fire4 = _bfs(list(burning), open_set, N4)

        def timed_home(start, t_start):
            if start[1] >= safe_from:
                return True
            seen = {start}
            dq = deque([(start, t_start)])
            while dq:
                c, t = dq.popleft()
                nt = t + tpc
                for di, dj in N8:
                    n = (c[0] + di, c[1] + dj)
                    if n in seen or n not in passable:
                        continue
                    if fire4.get(n, BIG) * FIRE_T <= nt:
                        continue
                    if n[1] >= safe_from:
                        return True
                    seen.add(n)
                    dq.append((n, nt))
            return False

        robot_far = robot[1] <= PART_ROW
        risk_live = has_alarm and door_open and not passed

        def alarm_p(T):
            if not risk_live or T <= 0:
                return 0.0
            if on and deadline is not None:
                return 0.0 if tick + T + MARGIN <= deadline else 1.0
            lo = max(tick, E - W)
            hi = max(L - W, lo + 1)
            X = tick + T + MARGIN - W
            if X <= lo:
                return 0.0
            return min(1.0, (X - lo) / float(hi - lo))

        home = obs.get("home") or {}
        home_now = home.get("ticks")

        all_floor = [it for it in obs.get("items", [])
                     if it.get("where") == "floor" and it.get("kind", "item") != "person"
                     and (it.get("value") or 0) > 0]
        floor = [it for it in all_floor if it["id"] not in self.skip]
        near_rem = sum(it["value"] for it in floor
                       if it["cell"][1] >= PART_ROW + 1 and it.get("ticks_to_get") is not None)

        # ---- candidates ----
        cands = []
        loose = []
        for it in floor:
            c = it.get("ticks_to_get")
            if c is None:
                continue
            cell = tuple(it["cell"])
            dest, best_k = None, None
            for di, dj in [(0, 0)] + N8:
                n = (cell[0] + di, cell[1] + dj)
                if n in robot_dist:
                    k = (robot_dist[n], home_dist.get(n, BIG))
                    if best_k is None or k < best_k:
                        best_k, dest = k, n
            if dest is None:
                dest = cell
            hd = home_dist.get(dest)
            if hd is None:
                continue
            home_after = hd * tpc + drop_t
            if tick + c + home_after > limit + 8:
                continue
            strict_time = tick + c + home_after <= limit
            tb = 0.0 if it.get("burning") else fire4.get(cell, BIG) * FIRE_T
            gain = it["value"] - iloss * it.get("start", it["value"]) * max(0.0, c - tb)
            if it.get("burning"):
                gain = it["value"] - iloss * it.get("start", it["value"]) * c
            if gain <= 0.05:
                continue
            dest_far = dest[1] <= PART_ROW
            if effect_end:
                T = c + home_after if risk_live else 0
                other = bag_value
            else:
                if dest_far:
                    ed = near_dist.get(dest)
                    if ed is None:
                        continue
                    T = c + ed * tpc
                elif robot_far:
                    ed = near_dist.get(robot)
                    T = ed * tpc if ed is not None else c
                else:
                    T = 0
                own_near = it["value"] if cell[1] >= PART_ROW + 1 else 0.0
                other = bag_value + 0.5 * max(0.0, near_rem - own_near)
            p = alarm_p(T)
            if p >= 1.0:
                continue
            eff = gain * (1 - p) - p * other
            if eff <= 0:
                continue
            extra = max(0, home_after - home_now) if home_now is not None else 0
            score = eff / (c + 0.5 * extra + 5.0)
            if tb < 150:
                score *= 1.0 + (150 - tb) / 300.0
            entry = {"score": score, "id": it["id"], "p": p, "gain": gain}
            if strict_time and timed_home(dest, c):
                cands.append(entry)
            elif p <= 0.35 and gain >= 0.3:
                loose.append(entry)

        best = max(cands, key=lambda d: d["score"]) if cands else None

        # ---- with a bag ----
        if bag:
            if home_now is None:
                return ("home", True)
            if best is None:
                return ("home",)
            if tick + home_now + 12 >= limit:
                return ("home",)
            if best["p"] > 0 and best["p"] * bag_value > 0.25 * best["gain"]:
                return ("home",)
            return ("get", best["id"])

        # ---- empty bag ----
        if best is not None:
            return ("get", best["id"])
        if loose:
            lb = max(loose, key=lambda d: d["score"])
            return ("get", lb["id"])

        # rare fire crossing: empty bag, high health, short exposure
        health = obs.get("health", 0)
        if health >= 70:
            rk = _fire_dij([robot], open_set | {robot}, burning)
            hk = _fire_dij([c for c in open_set if c[1] >= safe_from], open_set | {robot}, burning)
            fbest = None
            for it in floor:
                if it.get("ticks_to_get") is not None or it["value"] < 2:
                    continue
                cell = tuple(it["cell"])
                dest, dk = None, BIG
                for di, dj in [(0, 0)] + N8:
                    n = (cell[0] + di, cell[1] + dj)
                    if rk.get(n, BIG) < dk:
                        dk, dest = rk[n], n
                if dest is None or dk >= BIG:
                    continue
                hkk = hk.get(dest, BIG)
                if hkk >= BIG:
                    continue
                f1, s1 = divmod(dk, 1000)
                fh, sh = divmod(hkk, 1000)
                if f1 > 2 or fh > 1:
                    continue
                if health - 8 * (f1 + fh) - 10 < 45:
                    continue
                c = s1 * tpc + pick_t
                back = sh * tpc + drop_t
                if tick + c + back + 10 > limit:
                    continue
                T = c + back if (effect_end or dest[1] <= PART_ROW or robot_far) else 0
                if alarm_p(T) > 0.05:
                    continue
                tb = 0.0 if it.get("burning") else fire4.get(cell, BIG) * FIRE_T
                gain = it["value"] - iloss * it.get("start", it["value"]) * max(0.0, c - tb)
                if gain < 1.5:
                    continue
                sc = 0.5 * gain / (c + 5.0)
                if fbest is None or sc > fbest[0]:
                    fbest = (sc, it["id"])
            if fbest is not None:
                return ("get", fbest[1], True)

        # ---- nothing to fetch now: never quit while value remains ----
        if not all_floor:
            return None
        if not rob.get("in_safe") and not last_go_failed:
            tgt, td = None, BIG
            for c in home_src:
                d = robot_dist.get(c)
                if d is not None and d < td:
                    td, tgt = d, c
            if tgt is not None and tgt != robot:
                return ("go", (int(tgt[0]), int(tgt[1])))
        return ("wait", 10)
```