The recorded games point to five changes from the reflex:

- **Collect, then bank once.** The planner fills the bag over one trip and banks near the end. The reflex walks home after every pick, which wastes most of its time.
- **Never cross fire with a bag on low health.** Bags were lost in rooms 103, 105 and 106 that way. Crossing with an empty bag costs no banked value, so it is allowed. With a bag, it is allowed only if health covers the fire cells out and back, with a margin.
- **Plan its own routes.** The program runs its own fire-free and fire-crossing routes over the grid. Wet cells cost more, since a burst can flood the room. From these it knows the way home from each item, not only from the robot.
- **Rank items by urgency, not value alone.** It weighs value lost before arrival, how close the fire is, items already burning, items in water after the burst, and the extra walk home. Items it cannot bank before the predicted end are skipped. That end is extrapolated from how fast the burning share grows, and the margin rises as the bag fills.
- **Stop when done.** Standing in the safe strip waiting, or standing in fire (room 107), gained nothing, so the program stops. Items whose fetch failed twice are dropped.

```python
"""Burst-task policy: multi-item trips, own route planning (fire, water), risk-aware banking."""
import heapq

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB9 = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.fails = {}          # item id -> failed fire-free gets
        self.fire_tried = set()  # items a fire-crossing get failed on
        self.hist = []           # (tick, burning share)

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

    # ---------- routing ----------
    def _field(self, sources, opn, burn, cost, allow_fire):
        dist = {}
        heap = []
        for s, f0 in sources:
            k = (f0, 0)
            if s not in dist or k < dist[s]:
                dist[s] = k
                heapq.heappush(heap, (f0, 0, s))
        while heap:
            f, t, c = heapq.heappop(heap)
            if dist.get(c) != (f, t):
                continue
            for dx, dy in NB4:
                a = (c[0] + dx, c[1] + dy)
                if a not in opn:
                    continue
                fa = a in burn
                if fa and not allow_fire:
                    continue
                nk = (f + (1 if fa else 0), t + cost(a))
                if a not in dist or nk < dist[a]:
                    dist[a] = nk
                    heapq.heappush(heap, (nk[0], nk[1], a))
        return dist

    @staticmethod
    def _near(field, cell, opn):
        best = None
        for dx, dy in NB9:
            c = (cell[0] + dx, cell[1] + dy)
            if c in opn and c in field:
                if best is None or field[c] < best:
                    best = field[c]
        return best

    # ---------- main ----------
    def _decide(self, obs):
        tick = obs["tick"]
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        self.hist.append((tick, share))

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            if last[0] == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.fire_tried.add(k)
                else:
                    self.fails[k] = self.fails.get(k, 0) + 1

        costs = obs.get("costs") or {}
        step = costs.get("ticks_per_cell", 4)
        drop = costs.get("drop_ticks", 5)
        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open", []))
        burn = set(tuple(c) for c in g.get("burning", []))
        safe_from = g.get("safe_rows_from", 11)
        fl = obs.get("flood")
        wet = set(tuple(c) for c in (fl.get("wet") or [])) if fl else set()
        slow = (fl.get("slow") or 2) if fl else 1
        wloss = (fl.get("item_loss_per_tick") or 0.01) if fl else 0.0
        floss = costs.get("item_loss_per_tick", 0.02)

        def cost(c):
            return step * (slow if c in wet else 1)

        robot = obs["robot"]
        rcell = tuple(robot["cell"])
        health = obs.get("health", 100)
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value") or 1.0
        ticks_left = obs.get("ticks_left", 500 - tick)

        # predicted end of the episode
        rate = share / max(tick, 1)
        for t0, s0 in reversed(self.hist):
            if t0 <= tick - 50:
                if tick > t0:
                    rate = max(rate, (share - s0) / (tick - t0))
                break
        rate = max(rate, 0.0004)
        end_est = tick + 0.7 * max(0.0, end_share - share) / rate
        end_est = min(end_est, tick + ticks_left)

        safe_cells = [c for c in opn if c[1] >= safe_from]
        home_free = self._field([(c, 0) for c in safe_cells if c not in burn],
                                opn, burn, cost, False)
        home_fire = self._field([(c, 1 if c in burn else 0) for c in safe_cells],
                                opn, burn, cost, True)
        rob_fire = self._field([(rcell, 0)], opn, burn, cost, True)

        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        if home_ticks is not None:
            h_now = home_ticks
        else:
            k = home_fire.get(rcell)
            h_now = (k[1] + drop) if k else 200

        burn_list = list(burn)

        def fire_dist(cell):
            if not burn_list:
                return 99
            return min(abs(cell[0] - b[0]) + abs(cell[1] - b[1]) for b in burn_list)

        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05
                 and it.get("kind", "item") != "person"]
        bag_frac = bag_value / total

        # ----- fire-free candidates -----
        best, best_s = None, -1.0
        for it in items:
            k = it["id"]
            gt = it.get("ticks_to_get")
            if gt is None or self.fails.get(k, 0) >= 2:
                continue
            cell = tuple(it["cell"])
            v = it["value"]
            start = it.get("start", v) or v
            loss = 0.0
            if it.get("burning"):
                loss = floss * start
            elif it.get("in_water"):
                loss = wloss * start
            v_arr = v - loss * gt
            if v_arr <= 0.05:
                continue
            hk = self._near(home_free, cell, opn)
            free_home = hk is not None
            if free_home:
                h = hk[1] + drop
            else:
                if home_ticks is None and bag:
                    continue  # do not deepen a trap while carrying
                fk = self._near(home_fire, cell, opn)
                if fk is None:
                    continue
                h = fk[1] + drop
                if health - 12 * fk[0] < 25:
                    continue
            margin = 15 + 0.15 * (gt + h) + 30 * (bag_value + v_arr) / total
            if tick + gt + h + margin > end_est:
                continue
            d = 0 if it.get("burning") else fire_dist(cell)
            threat = 1.0 + 1.5 / (1 + d)
            if it.get("in_water"):
                threat *= 1.5
            s = v_arr * threat / (gt + 0.5 * max(0, h - h_now) + 5)
            if not free_home:
                s *= 0.6
            if s > best_s:
                best, best_s = it, s
        if best is not None:
            return ("get", best["id"])

        # ----- fire-crossing candidates -----
        fbest, fbest_s = None, -1.0
        for it in items:
            k = it["id"]
            if k in self.fire_tried or it.get("ticks_to_get") is not None:
                continue
            v = it["value"]
            if v < 1.0:
                continue
            cell = tuple(it["cell"])
            ok = self._near(rob_fire, cell, opn)
            hk = self._near(home_fire, cell, opn)
            if ok is None or hk is None:
                continue
            t_out = ok[1] + 10
            t_back = hk[1] + drop
            need = 12 * (ok[0] + hk[0]) + (20 if bag else 10)
            if health <= need:
                continue
            start = it.get("start", v) or v
            loss = floss * start if it.get("burning") else (wloss * start if it.get("in_water") else 0.0)
            v_arr = v - loss * t_out
            if v_arr < 0.5:
                continue
            margin = 20 + 0.2 * (t_out + t_back) + 30 * (bag_value + v_arr) / total
            if tick + t_out + t_back + margin > end_est:
                continue
            s = v_arr / (t_out + t_back + 8 * (ok[0] + hk[0]) + 5)
            if s > fbest_s:
                fbest, fbest_s = it, s
        if fbest is not None and (not bag or home_ticks is None or fbest_s > 0.05 + bag_frac * 0.1):
            if not bag or home_ticks is None:
                return ("get", fbest["id"], True)

        # ----- bank -----
        if bag:
            if home_ticks is not None:
                return ("home",)
            return ("home", True)

        # nothing worth doing; stop (banked value is kept)
        return None
```