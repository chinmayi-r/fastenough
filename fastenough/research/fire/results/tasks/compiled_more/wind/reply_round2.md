The recorded games and the previous program's scores point to these changes:

- **Thinking time.** The slow agent lost most rooms by standing 30–80 ticks per decision. This program has no pause.
- **Why the previous program trailed the reflex (0.46 against 0.62).** Its wind and turn fire model rejected safe trips outright. It then parked and waited with value still on the floor (rooms 115, 118, 119).
- **Risk changes priority, not eligibility.** Any item with a fire-free route stays a candidate. Predicted fire, the coming wind turn and embers only lower or raise its priority.
- **Spread speed is fitted each round.** The program compares predicted and actual burning cells every 20 or more ticks and adjusts.
- **Episode end is predicted.** It uses the recent growth of the burning share, plus a fire-model estimate. Trips that would finish after the predicted end are skipped. With a bag, the robot heads home early.
- **Scoring.** Items are ranked by value at pick time × urgency (how soon their cell burns) ÷ (round-trip time + 40). Value still counts most, as in the reflex, but near and threatened items move up.
- **Batching is cautious.** A second item joins the bag only if the detour is short (24 ticks, or 40 for a valuable threatened item) and the predicted fire leaves a wide margin.
- **Trapped with a bag.** If no fire-free way home exists, the robot walks home through fire instead of stopping. The reflex quits there and loses the bag anyway.
- **Crossing fire for an item.** This is allowed when the estimated health cost leaves a margin.
- **No stalls.** A command that failed without spending ticks is never repeated straight away.

```python
"""Wind-task program: reflex-like fetching with priority shaped by a calibrated wind fire model,
predicted episode end, cautious batching, fire crossing when cheap, home through fire when trapped."""

import math
import heapq
from collections import deque

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _norm(x):
    if isinstance(x, (list, tuple)):
        return tuple(_norm(y) for y in x)
    return x


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        costs = rules.get("costs") or {}
        self.tpc = float(costs.get("ticks_per_cell", 4))
        self.pick_t = float(costs.get("pick_ticks", 10))
        self.drop_t = float(costs.get("drop_ticks", 5))
        self.iloss = float(costs.get("item_loss_per_tick", 0.02))
        self.hloss = float(costs.get("health_loss_per_tick", 2.0))
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.B = 12.0
        self.snap = None
        self.hist = []
        self.plan = None
        self.cells = set()
        self.burning = set()
        self.safe_from = 11

    # ------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            cmd = self._decide(obs)
        except Exception:
            cmd = self._fallback(obs)
        try:
            last, res = obs.get("last_command"), obs.get("last_result")
            if (cmd is not None and last is not None and res is not None
                    and not res.get("done") and not res.get("ticks")
                    and _norm(cmd) == _norm(last)):
                return ("wait", 3)
        except Exception:
            pass
        return cmd

    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                return ("home",) if h.get("ticks") is not None else ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and (i.get("value") or 0) > 0
                    and i.get("cells_away") is not None and i.get("kind", "item") != "person"]
            if todo:
                best = max(todo, key=lambda i: (i["value"], -(i.get("ticks_to_get") or 0)))
                return ("get", best["id"])
            if any(i.get("where") == "floor" and (i.get("value") or 0) > 0 for i in obs.get("items", [])):
                return ("wait", 10)
            return None
        except Exception:
            return None

    # ------------------------------------------------------------ main
    def _decide(self, obs):
        tick = int(obs.get("tick") or 0)
        g = obs["grid"]
        self.burning = set(tuple(c) for c in (g.get("burning") or []))
        self.cells = set(tuple(c) for c in (g.get("open") or [])) | self.burning
        self.safe_from = int(g.get("safe_rows_from", 11))

        wind = self._wind(obs, tick)
        self._calibrate(tick, wind)
        T = self._fire_times(wind)
        tl = obs.get("ticks_left")
        cap = float(tick + tl) if tl is not None else 500.0
        pend = self._pred_end(obs, tick, T, cap)

        robot = tuple(obs["robot"]["cell"])
        health = float(obs.get("health") or 0)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]
        total = float(obs.get("total_value") or 1.0) or 1.0

        if obs.get("bag"):
            return self._with_bag(obs, tick, T, pend, cap, robot, items, total)
        return self._empty(obs, tick, T, pend, cap, robot, items, total, health)

    # ------------------------------------------------------------ fire model
    def _wind(self, obs, tick):
        w = obs.get("wind")
        vec, s, ember, jump, turn_off = None, 1.0, 0.0, 0, None
        if isinstance(w, dict):
            v = w.get("vector")
            if v is not None:
                vec = (int(round(v[0])), int(round(v[1])))
                if vec == (0, 0):
                    vec = None
            s = max(1.0, float(w.get("strength") or 1.0))
            ember = float(w.get("ember") or 0.0)
            jump = int(w.get("jump") or 0)
            latest = w.get("latest")
            if not w.get("turned") and latest is not None and tick < float(latest):
                turn_off = max(0.0, float(w.get("earliest") or 0) - tick)
        return vec, s, ember, jump, turn_off

    def _dij(self, src, vec, s, B, ember, jump, cap):
        T = {c: INF for c in self.cells}
        h = []
        for c in src:
            if c in T:
                T[c] = 0.0
                h.append((0.0, c))
        heapq.heapify(h)
        fast, slow = B / s, B * s
        ej = (0.7 / ember) if ember > 0 else None
        while h:
            t, c = heapq.heappop(h)
            if t > T[c] or t > cap:
                continue
            i, j = c
            for di, dj in DIRS:
                n = (i + di, j + dj)
                if n not in T:
                    continue
                if vec is not None:
                    dot = di * vec[0] + dj * vec[1]
                    cost = fast if dot > 0 else (slow if dot < 0 else B)
                else:
                    cost = B
                nt = t + cost
                if nt < T[n]:
                    T[n] = nt
                    heapq.heappush(h, (nt, n))
            if vec is not None and ej is not None and jump > 0:
                n = (i + vec[0] * jump, j + vec[1] * jump)
                if n in T:
                    nt = t + ej
                    if nt < T[n]:
                        T[n] = nt
                        heapq.heappush(h, (nt, n))
        return T

    def _calibrate(self, tick, wind):
        vec, s, ember, jump, _ = wind
        if not self.burning:
            return
        if self.snap is None:
            self.snap = (tick, set(self.burning))
            return
        t0, S0 = self.snap
        dt = tick - t0
        if dt < 20:
            return
        act = len(self.burning)
        if act > len(S0):
            bestB, bestd = None, INF
            for B in (4.0, 6.0, 8.0, 10.0, 13.0, 16.0, 20.0, 26.0, 34.0, 45.0):
                T0 = self._dij(S0, vec, s, B, ember, jump, dt + 1)
                cnt = sum(1 for x in T0.values() if x <= dt)
                d = abs(cnt - act)
                if d < bestd:
                    bestB, bestd = B, d
            if bestB is not None:
                self.B = max(4.0, min(60.0, (self.B * bestB) ** 0.5))
        elif dt >= 40:
            self.B = min(60.0, self.B * 1.25)
        else:
            return
        self.snap = (tick, set(self.burning))

    def _fire_times(self, wind):
        vec, s, ember, jump, turn_off = wind
        T = self._dij(self.burning, vec, s, self.B, ember, jump, 800)
        if turn_off is not None:
            Ti = self._dij(self.burning, None, 1.0, self.B, 0.0, 0, 800)
            T = {c: min(T[c], turn_off + Ti[c]) for c in T}
        return T

    def _pred_end(self, obs, tick, T, cap):
        share = float(obs.get("burning_share") or 0.0)
        es = float(obs.get("end_share") or self.end_share)
        self.hist.append((tick, share))
        if len(self.hist) > 300:
            self.hist = self.hist[-300:]
        rate_pred = None
        ref = None
        for t0, s0 in self.hist:
            if 20 <= tick - t0 <= 80:
                ref = (t0, s0)
        if ref is not None:
            t0, s0 = ref
            r = (share - s0) / float(tick - t0)
            if r > 0:
                rate_pred = tick + 0.9 * (es - share) / r
        model_pred = None
        nb = len(self.burning)
        N = nb / share if (share > 0.001 and nb > 0) else float(len(self.cells))
        need = int(math.ceil(es * N))
        vals = sorted(T.values())
        if 0 < need <= len(vals) and vals[need - 1] < INF:
            model_pred = tick + vals[need - 1]
        pend = cap
        if rate_pred is not None:
            pend = min(pend, rate_pred)
            if model_pred is not None:
                pend = min(pend, model_pred + 30)
        elif model_pred is not None:
            pend = min(pend, model_pred + 15)
        return pend

    # ------------------------------------------------------------ routes
    def _is_safe(self, c):
        return c[1] >= self.safe_from

    def _reach(self, cell):
        i, j = cell
        return lambda c: max(abs(c[0] - i), abs(c[1] - j)) <= 1

    def _bfs(self, start, goal, avoid):
        if goal(start):
            return [start]
        prev = {start: None}
        q = deque([start])
        while q:
            c = q.popleft()
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n in prev or n not in self.cells:
                    continue
                if avoid and n in self.burning:
                    continue
                prev[n] = c
                if goal(n):
                    path = [n]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return path[::-1]
                q.append(n)
        return None

    def _least_fire(self, start, goal):
        dist = {start: 0}
        prev = {start: None}
        h = [(0, start)]
        while h:
            d, c = heapq.heappop(h)
            if d > dist[c]:
                continue
            if goal(c):
                path = [c]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return path[::-1]
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n not in self.cells:
                    continue
                nd = d + 1 + (60 if n in self.burning else 0)
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(h, (nd, n))
        return None

    def _slack(self, path, t0, T):
        m = INF
        for k, c in enumerate(path):
            if c in self.burning:
                continue
            m = min(m, T.get(c, INF) - (t0 + self.tpc * k))
        return m

    def _trip(self, p, T):
        reach = p[-1]
        nf_out = sum(1 for c in p[1:] if c in self.burning)
        h2 = self._bfs(reach, self._is_safe, True)
        if h2 is None:
            h2 = self._least_fire(reach, self._is_safe)
            if h2 is None:
                return None
        nf2 = sum(1 for c in h2[1:] if c in self.burning)
        tg = self.tpc * (len(p) - 1) + self.pick_t
        th2 = self.tpc * (len(h2) - 1) + self.drop_t
        hcost = self.hloss * (self.tpc * (nf_out + nf2) + (self.pick_t if reach in self.burning else 0.0))
        sl = min(self._slack(p, 0, T),
                 (T.get(reach, INF) - tg) if reach not in self.burning else INF,
                 self._slack(h2, tg, T))
        return {"tg": tg, "th2": th2, "tot": tg + th2, "nf": nf_out + nf2,
                "hcost": hcost, "sl": sl, "reach": reach, "h2": h2}

    def _vpick(self, it, tg, T):
        v = float(it.get("value") or 0)
        start = float(it.get("start") or v)
        cell = tuple(it["cell"])
        Ti = 0.0 if it.get("burning") else T.get(cell, INF)
        return max(0.0, v - self.iloss * start * max(0.0, tg - Ti)), Ti

    # ------------------------------------------------------------ bag carried
    def _with_bag(self, obs, tick, T, pend, cap, robot, items, total):
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        if home_ticks is None:
            return ("home", True)
        if robot in self.burning or robot[1] >= self.safe_from:
            return ("home",)
        hp = self._bfs(robot, self._is_safe, True)
        if hp is None:
            return ("home", True)
        bag = obs.get("bag") or []
        bag_val = float(obs.get("bag_value") or 0)
        share = float(obs.get("burning_share") or 0)
        if (self._slack(hp, 0, T) < 15 or tick + home_ticks > pend - 15
                or len(bag) >= 4 or share > 0.38):
            return ("home",)
        need = 25.0 + 40.0 * bag_val / total
        best, bs = None, 0.0
        for it in items:
            if it.get("cells_away") is None or (it.get("value") or 0) <= 0.05:
                continue
            cell = tuple(it["cell"])
            p = self._bfs(robot, self._reach(cell), True)
            if p is None:
                continue
            ev = self._trip(p, T)
            if ev is None or ev["nf"] > 0:
                continue
            tg = float(it.get("ticks_to_get") or ev["tg"])
            tot = tg + ev["th2"]
            extra = tot - float(home_ticks)
            vp, Ti = self._vpick(it, tg, T)
            if vp <= 0.05:
                continue
            limit = 24.0
            if vp >= 0.15 * total and Ti < 150:
                limit = 40.0
            if extra > limit:
                continue
            if tick + tot > min(cap - 5, pend - 20):
                continue
            if ev["sl"] < need:
                continue
            sc = vp / max(extra, 4.0)
            if sc > bs:
                best, bs = it, sc
        if best is not None:
            return ("get", best["id"])
        return ("home",)

    # ------------------------------------------------------------ empty bag
    def _empty(self, obs, tick, T, pend, cap, robot, items, total, health):
        best, bs, bcross = None, 0.0, False
        for it in items:
            v = float(it.get("value") or 0)
            if v <= 0.05:
                continue
            cell = tuple(it["cell"])
            free = it.get("cells_away") is not None
            p = self._bfs(robot, self._reach(cell), True) if free else None
            if p is None:
                p = self._least_fire(robot, self._reach(cell))
                if p is None:
                    continue
            ev = self._trip(p, T)
            if ev is None:
                continue
            tg = ev["tg"]
            if free and ev["nf"] == 0 and it.get("ticks_to_get") is not None:
                tg = float(it["ticks_to_get"])
            tot = tg + ev["th2"]
            if tick + tot > min(cap - 3, pend - 5):
                continue
            crossing = ev["hcost"] > 0
            if crossing and health - ev["hcost"] - 16 < 25:
                continue
            vp, Ti = self._vpick(it, tg, T)
            if vp <= 0.05 or (crossing and vp < 0.5):
                continue
            sl = ev["sl"]
            pen = 1.0 if sl >= 25 else (0.75 if sl >= 0 else 0.45)
            if crossing:
                pen *= 0.6
            urg = 1.0 + 0.8 * max(0.0, 150.0 - min(Ti, 150.0)) / 150.0
            sc = vp * urg * pen / (tot + 40.0)
            if it["id"] == self.plan:
                sc *= 1.25
            if sc > bs:
                best, bs, bcross = it, sc, crossing
        if best is not None:
            self.plan = best["id"]
            if bcross or best.get("cells_away") is None:
                return ("get", best["id"], True)
            return ("get", best["id"])
        self.plan = None

        if robot in self.burning:
            p = self._least_fire(robot, lambda c: c not in self.burning and T.get(c, INF) >= 10)
            if p is None or len(p) < 2:
                p = self._least_fire(robot, lambda c: c not in self.burning)
            if p is not None and len(p) >= 2:
                return ("go", p[-1], True)
            return ("wait", 1)

        anything = any((it.get("value") or 0) > 0.05 for it in items)
        if not anything:
            return None
        if robot[1] < self.safe_from:
            hp = self._bfs(robot, self._is_safe, True)
            if hp is not None and len(hp) >= 2:
                return ("go", hp[-1])
        return ("wait", 10)
```