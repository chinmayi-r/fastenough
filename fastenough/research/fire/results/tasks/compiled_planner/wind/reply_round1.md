The recorded games show four patterns, and the program follows each:

- **Batching:** the planner almost never banked after every pick. It filled the bag and walked home once. The program does the same, but only while the walk out, the pick and the walk home all stay ahead of a predicted fire.
- **Fire prediction:** the fire's arrival time per cell is shortest-path time from the burning cells. A step downwind costs 1/strength, upwind costs ×strength. The speed is learned from how far the front moves between observations, and the prediction is made 30 % pessimistic.
- **Wind turn:** before the wind turns, cells can also be reached at sideways speed in every direction, but only after the earliest turn tick.
- **Bank deadline:** a backward pass gives, for each cell, the latest time to stand there and still bank before the fire or the episode end. The end is the 500-tick cap or the 50 % share, predicted from the same fire model.
- **Margin:** the safety margin grows with the value at stake. When no item fits within it, the robot banks.
- **Threatened items first:** items about to burn, or whose window is closing, get priority (rooms 100, 102, 108).
- **Crossing fire:** the planner did this freely with an empty bag after banking, since only the item is at risk. The program does this when nothing fire-free is left, or for a decaying item worth twice the best fire-free one. With a load it crosses fire only to get home when no fire-free route remains (rooms 103, 105).
- **No idle waiting:** it never stands waiting. It stops when nothing is left.
- **Safety:** failed gets are skipped from then on, and any error falls back to the reflex rule.

```python
import heapq
import math

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = 1e9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.skip_fire = set()   # through-fire gets that failed
        self.home_fire_failed = False
        self.prev_burning = None
        self.prev_wd = None
        self.prev_tick = None
        self.sum_adv = 1.2       # prior: 0.04 sideways cells per tick
        self.sum_dt = 30.0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            self._note_result(obs)
        except Exception:
            pass
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                return None

    def _note_result(self, obs):
        last, res = obs.get("last_command"), obs.get("last_result")
        if not last or not res or res.get("done"):
            return
        kind = last[0]
        if kind == "get" and len(last) >= 2:
            k = last[1]
            if len(last) >= 3 and last[2] is True:
                self.skip_fire.add(k)
            else:
                self.skip.add(k)
        elif kind == "home":
            if len(last) >= 2 and last[1] is True:
                self.home_fire_failed = True

    def _fallback(self, obs):
        if obs.get("bag"):
            h = obs.get("home")
            if h and h.get("ticks") is not None:
                return ("home",)
            if self.home_fire_failed:
                return None
            return ("home", True)
        todo = [i for i in obs.get("items", [])
                if i.get("where") == "floor" and (i.get("value") or 0) > 0
                and i["id"] not in self.skip and i.get("cells_away") is not None
                and i.get("kind", "item") != "person"]
        if not todo:
            return None
        best = max(todo, key=lambda i: (i["value"], -(i.get("ticks_to_get") or 0)))
        return ("get", best["id"])

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _fire_dist(sources, domain, vec, strength):
        dist = {}
        h = []
        for c in sources:
            dist[c] = 0.0
            h.append((0.0, c))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in domain:
                    continue
                if vec != (0, 0) and (dx, dy) == vec:
                    step = 1.0 / strength
                elif vec != (0, 0) and (-dx, -dy) == vec:
                    step = strength
                else:
                    step = 1.0
                nd = d + step
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    @staticmethod
    def _cross(starts, cells, burning):
        """(burning cells crossed, steps) from the start set to every cell."""
        dist = {}
        h = []
        for c in starts:
            d = (1 if c in burning else 0, 0)
            if d < dist.get(c, (INF, INF)):
                dist[c] = d
                h.append((d, c))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, (INF, INF)):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in cells:
                    continue
                nd = (d[0] + (1 if n in burning else 0), d[1] + 1)
                if nd < dist.get(n, (INF, INF)):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    # ------------------------------------------------------------------- main
    def _decide(self, obs):
        tick = obs["tick"]
        ticks_left = obs.get("ticks_left", 500 - tick)
        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        open_ = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        walls = set(tuple(c) for c in grid.get("walls", []))
        domain = (open_ | burning) - walls

        w = obs.get("wind")
        if w:
            vec = tuple(w.get("vector") or (0, 0))
            strength = float(w.get("strength") or 1.0)
            turned = bool(w.get("turned"))
            earliest = w.get("earliest")
        else:
            vec, strength, turned, earliest = (0, 0), 1.0, True, None
        if strength <= 0:
            strength = 1.0

        # fire field and speed estimate
        wd = self._fire_dist(burning, domain, vec, strength) if burning else {}
        if self.prev_tick is not None and tick > self.prev_tick and self.prev_wd is not None \
                and self.prev_burning:
            dt = tick - self.prev_tick
            s_old = self.sum_adv / self.sum_dt
            cap = 4.0 + 2.0 * s_old * dt
            new = burning - self.prev_burning
            advs = [self.prev_wd[c] for c in new if c in self.prev_wd and self.prev_wd[c] <= cap]
            self.sum_adv += max(advs) if advs else 0.0
            self.sum_dt += dt
        self.prev_burning = set(burning)
        self.prev_wd = wd
        self.prev_tick = tick
        s = min(0.3, max(0.01, self.sum_adv / self.sum_dt))
        sp = s * 1.3

        Tf = {}
        for c, d in wd.items():
            Tf[c] = tick + d / sp
        if not turned and burning and vec != (0, 0):
            wdi = self._fire_dist(burning, domain, (0, 0), 1.0)
            e0 = earliest if earliest is not None else tick
            for c, d in wdi.items():
                t2 = max(tick + d / sp, e0)
                if t2 < Tf.get(c, INF):
                    Tf[c] = t2
        for c in burning:
            Tf[c] = tick

        # predicted end of episode
        share = obs.get("burning_share") or 0.0
        end_share = obs.get("end_share") or 0.5
        floor_total = len(burning) / share if share > 0.001 else max(1, len(domain))
        target = end_share * floor_total
        T_end = tick + ticks_left
        if wd:
            times = sorted(tick + d / s for d in wd.values())
            k = int(math.ceil(target)) - 1
            if 0 <= k < len(times):
                T_end = min(T_end, tick + (times[k] - tick) * 0.85)

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        bag = obs.get("bag") or []
        bag_val = obs.get("bag_value") or 0.0
        health = obs.get("health", 100)
        total = obs.get("total_value") or 1.0
        home = obs.get("home") or {}
        home_ok = home.get("ticks") is not None
        in_fire = bool(robot.get("in_fire"))
        in_safe = bool(robot.get("in_safe"))

        # ---- bag in danger: go home now
        if bag:
            if in_safe:
                return ("drop",)
            if health < 25 or in_fire:
                if home_ok:
                    return ("home",)
                return None if self.home_fire_failed else ("home", True)
            if not home_ok:
                return None if self.home_fire_failed else ("home", True)

        # ---- forward earliest arrival, fire-free and ahead of predicted fire
        E = {rc: tick}
        h = [(tick, rc)]
        while h:
            t, c = heapq.heappop(h)
            if t > E.get(c, INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in open_ or n in burning:
                    continue
                nt = t + 4
                if nt >= Tf.get(n, INF):
                    continue
                if nt < E.get(n, INF):
                    E[n] = nt
                    heapq.heappush(h, (nt, n))

        # ---- backward latest time to stand on a cell and still bank
        L = {}
        h = []
        base = T_end - 10
        for c in open_:
            if c[1] >= safe_from and c not in burning:
                v = min(base, Tf.get(c, INF) - 5)
                L[c] = v
                h.append((-v, c))
        heapq.heapify(h)
        while h:
            nv, c = heapq.heappop(h)
            v = -nv
            if v < L.get(c, -INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in open_ or n in burning:
                    continue
                cand = min(Tf.get(n, INF) - 1, v - 4)
                if cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(h, (-cand, n))

        items = [i for i in obs.get("items", [])
                 if i.get("where") == "floor" and (i.get("value") or 0) > 0.01
                 and i.get("kind", "item") != "person"]

        def v_at(it, td):
            start = it.get("start") or it.get("value") or 0.0
            rate = 0.02 * start
            ic = tuple(it["cell"])
            if it.get("burning") or ic in burning:
                return max(0.0, it["value"] - rate * (td - tick))
            tfi = Tf.get(ic, INF)
            if tfi < td:
                return max(0.0, it["value"] - rate * (td - tfi))
            return it["value"]

        # ---- fire-free candidates that keep the bag safe
        best, best_score = None, -1.0
        fallback, fb_score = None, -1.0
        best_free_v = 0.0
        for it in items:
            if it["id"] in self.skip or it.get("cells_away") is None:
                continue
            ic = tuple(it["cell"])
            tfi = Tf.get(ic, INF)
            chosen = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (ic[0] + dx, ic[1] + dy)
                    if p not in E:
                        continue
                    td = E[p] + 10
                    if td > Tf.get(p, INF):
                        continue
                    vp = v_at(it, td)
                    margin = 6 + 40.0 * (bag_val + vp) / total
                    if not bag:
                        margin = 4 + 20.0 * vp / total
                    slack = L.get(p, -INF) - td
                    if slack >= margin and (chosen is None or td < chosen[0]):
                        chosen = (td, p, vp, slack)
            ttg = it.get("ticks_to_get") or 40
            fsc = it["value"] / (ttg + 15.0)
            if fsc > fb_score:
                fb_score, fallback = fsc, it
            if chosen is None:
                continue
            td, p, vp, slack = chosen
            if vp <= 0.05:
                continue
            best_free_v = max(best_free_v, vp)
            threat = max(0.0, tfi - tick)
            urg = 1.0 + 1.5 * math.exp(-max(0.0, slack) / 40.0) + math.exp(-threat / 50.0)
            score = vp * urg / ((td - tick) + 15.0)
            if score > best_score:
                best_score, best = score, it

        # ---- through-fire candidates (only with an empty bag)
        fire_pick = None
        if not bag and items:
            crossR = self._cross([rc], domain, burning)
            safe_cells = [c for c in domain if c[1] >= safe_from]
            crossS = self._cross(safe_cells, domain, burning)
            fbest, fsc_best, any_fire = None, -1.0, None
            for it in items:
                if it["id"] in self.skip_fire:
                    continue
                if it.get("cells_away") is not None and it["id"] not in self.skip:
                    continue  # fire-free route exists, handled above
                ic = tuple(it["cell"])
                bestn = None
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        p = (ic[0] + dx, ic[1] + dy)
                        if p in crossR and p in crossS:
                            n = crossR[p][0] + crossS[p][0]
                            steps = crossR[p][1] + crossS[p][1]
                            extra = 20 if p in burning else 0
                            key = (n, steps, extra)
                            if bestn is None or key < bestn:
                                bestn = key
                if bestn is None:
                    continue
                need = 8.0 * bestn[0] * 1.5 + bestn[2] + 15
                val = it["value"]
                if val <= 0.2:
                    continue
                if any_fire is None or val > any_fire["value"]:
                    any_fire = it
                if need <= health:
                    sc = val / (1.0 + bestn[0])
                    if sc > fsc_best:
                        fsc_best, fbest = sc, it
            if fbest is not None and fbest.get("burning") and best is not None \
                    and fbest["value"] >= 2.0 * best_free_v:
                return ("get", fbest["id"], True)
            fire_pick = fbest if fbest is not None else any_fire

        if best is not None:
            return ("get", best["id"])

        if bag:
            return ("home",) if home_ok else (None if self.home_fire_failed else ("home", True))

        # empty bag: nothing is at risk, so try what remains
        if fallback is not None:
            return ("get", fallback["id"])
        if fire_pick is not None:
            return ("get", fire_pick["id"], True)
        return None
```