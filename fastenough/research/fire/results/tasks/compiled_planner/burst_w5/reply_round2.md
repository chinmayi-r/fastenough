The recorded games point to three changes:

- **Room 114 (score 0.0):** the old program carried a full bag into fire for one more item and lost all of it. The new one never crosses fire while carrying. With a bag and no fire-free way home, it banks at once.
- **Rooms 110 and 111:** the old program died crossing fire after banking. Only the bag is lost then, but its health estimate was optimistic. The fire-crossing check now charges 10 health per fire cell plus a 25 buffer.
- **The main change is a forecast of when each cell will burn.** The program learns the fire's spread rate from what it sees between decisions. It then counts cells from the nearest fire (wet cells never burn) to give each cell an estimated burn time.
- **A fetch is allowed only if the robot can walk home from the item** through cells it reaches well before they burn. The safety margin tightens as the bag gets more valuable.
- **It banks early** when the forecast says the way home is about to close, or when the episode end (half the floor burning, or tick 500) is near.
- **It keeps the multi-item trips that worked.** It also accounts for value lost while fetching, both to fire and to water after the pipe bursts. Walks out of wet cells count as twice as slow. Items in or near water get extra priority.
- **With an empty bag it waits instead of stopping.** Waiting costs nothing, and the time estimates may loosen later.

```python
"""Burst-task policy v2: multi-item trips, fire-arrival forecast for safe routes home, no fire crossing with a bag."""
import heapq

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB8 = NB4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
NB9 = ((0, 0),) + NB8
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.fails = {}
        self.fire_tried = set()
        self.hist = []
        self.prev_burn = None
        self.prev_tick = None
        self.ign = 2.0
        self.expo = 2.0 / 0.03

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

    # ---------- fire forecast ----------
    def _update_spread(self, tick, burn, opn, wet):
        if self.prev_burn is not None and self.prev_tick is not None and tick > self.prev_tick:
            dt = tick - self.prev_tick
            new = burn - self.prev_burn
            front = set()
            for b in self.prev_burn:
                for dx, dy in NB8:
                    a = (b[0] + dx, b[1] + dy)
                    if a in opn and a not in self.prev_burn and a not in wet:
                        front.add(a)
            if front:
                self.expo += len(front) * dt
                self.ign += len(new)
        self.prev_burn = set(burn)
        self.prev_tick = tick
        p = self.ign / max(self.expo, 1e-6)
        return min(60.0, max(5.0, 0.6 / max(p, 1e-6)))

    @staticmethod
    def _eta(burn, opn, wet, tau):
        eta = {}
        q = []
        for b in burn:
            eta[b] = 0.0
            q.append(b)
        dist = {b: 0 for b in burn}
        i = 0
        while i < len(q):
            c = q[i]
            i += 1
            d = dist[c]
            for dx, dy in NB8:
                a = (c[0] + dx, c[1] + dy)
                if a in opn and a not in dist and a not in wet:
                    dist[a] = d + 1
                    eta[a] = (d + 1) * tau
                    q.append(a)
        return eta

    # ---------- routing ----------
    @staticmethod
    def _route(sources, opn, burn, eta, cost, f, m):
        dist = {}
        heap = []
        for c, t in sources:
            if t < dist.get(c, INF):
                dist[c] = t
                heapq.heappush(heap, (t, c))
        while heap:
            t, c = heapq.heappop(heap)
            if t > dist.get(c, INF):
                continue
            nt = t + cost(c)
            for dx, dy in NB4:
                a = (c[0] + dx, c[1] + dy)
                if a not in opn or a in burn:
                    continue
                if f is not None and nt > f * eta.get(a, INF) - m:
                    continue
                if nt < dist.get(a, INF):
                    dist[a] = nt
                    heapq.heappush(heap, (nt, a))
        return dist

    @staticmethod
    def _field(sources, opn, burn, cost, allow_fire):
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
            if c in field:
                if best is None or field[c] < best:
                    best = field[c]
        return best

    # ---------- main ----------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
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
        step = costs.get("ticks_per_cell", 4) or 4
        drop = costs.get("drop_ticks", 5) or 5
        pick = costs.get("pick_ticks", 10) or 10
        floss = costs.get("item_loss_per_tick", 0.02) or 0.02
        g = obs["grid"]
        opn = set(tuple(c) for c in (g.get("open") or []))
        burn = set(tuple(c) for c in (g.get("burning") or []))
        safe_from = g.get("safe_rows_from", 11)
        fl = obs.get("flood")
        wet = set(tuple(c) for c in (fl.get("wet") or [])) if fl else set()
        slow = (fl.get("slow") or 2) if fl else 1
        wloss = (fl.get("item_loss_per_tick") or 0.01) if fl else 0.0

        tau = self._update_spread(tick, burn, opn, wet)
        eta = self._eta(burn, opn, wet, tau)

        def cost(c):
            return step * (slow if c in wet else 1)

        robot = obs["robot"]
        rcell = tuple(robot["cell"])
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value") or 1.0
        ticks_left = obs.get("ticks_left", 500 - tick)
        cap = tick + (ticks_left if ticks_left is not None else 500 - tick)

        # predicted end of the episode by burnt share
        rate = share / max(tick, 1)
        for t0, s0 in reversed(self.hist):
            if t0 <= tick - 50:
                if tick > t0:
                    rate = max(rate, (share - s0) / (tick - t0))
                break
        rate = max(rate, 0.0004)
        end_est = tick + 0.7 * max(0.0, end_share - share) / rate
        end_est = min(end_est, cap - 2)

        safe_cells = set(c for c in opn if c[1] >= safe_from)

        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        home_fire = self._field([(c, 1 if c in burn else 0) for c in safe_cells],
                                opn, burn, cost, True)
        if home_ticks is not None:
            h_now = home_ticks
        else:
            k = home_fire.get(rcell)
            h_now = (k[1] + drop) if k else 200

        def home_time(dist):
            best = INF
            for c in safe_cells:
                t = dist.get(c)
                if t is not None and t < best:
                    best = t
            return best

        # ----- carrying: urgent banking checks -----
        if bag:
            if home_ticks is None:
                return ("home", True)
            if robot.get("in_fire"):
                return ("home",)
            if tick + h_now + 8 >= end_est:
                return ("home",)
            if rcell[1] >= safe_from:
                pass
            else:
                risk_b = bag_value / total
                dnow = self._route([(rcell, 0)], opn, burn, eta, cost,
                                   max(0.5, 0.8 - 0.3 * risk_b), 3)
                if home_time(dnow) == INF:
                    return ("home",)

        # ----- fire-free candidates -----
        outd = self._route([(rcell, 0)], opn, burn, eta, cost, None, 0)
        items = [it for it in (obs.get("items") or [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05
                 and it.get("kind", "item") != "person"]

        best, best_s = None, -1.0
        pending = False
        for it in items:
            k = it["id"]
            if self.fails.get(k, 0) >= 2:
                continue
            cell = tuple(it["cell"])
            tmin = INF
            for dx, dy in NB9:
                c = (cell[0] + dx, cell[1] + dy)
                t = outd.get(c)
                if t is not None and t < tmin:
                    tmin = t
            if tmin == INF:
                continue
            pcells = []
            for dx, dy in NB9:
                c = (cell[0] + dx, cell[1] + dy)
                if outd.get(c) == tmin:
                    pcells.append(c)
            t_pick = tmin + pick
            v = it["value"]
            start = it.get("start", v) or v
            if it.get("burning"):
                v_arr = v - floss * start * t_pick
            elif it.get("in_water"):
                v_arr = v - wloss * start * t_pick
            else:
                e_it = eta.get(cell, INF)
                v_arr = v - (floss * start * max(0.0, t_pick - e_it) if e_it < INF else 0.0)
            if v_arr <= 0.05:
                continue
            pending = True
            risk = (bag_value + v_arr) / total
            f_h = max(0.45, 0.85 - 0.5 * risk)
            m_h = 4 + 10 * risk
            hd = self._route([(c, t_pick) for c in pcells], opn, burn, eta, cost, f_h, m_h)
            t_home = home_time(hd)
            penal = 1.0
            if t_home == INF:
                if bag:
                    continue
                fk = self._near(home_fire, cell, opn)
                if fk is None or health - 10 * fk[0] - 20 <= 0:
                    continue
                t_home = t_pick + fk[1]
                penal = 0.5 if fk[0] > 0 else 0.7
            total_t = t_home + drop
            margin = 10 + 0.1 * total_t + 30 * risk
            if tick + total_t + margin > end_est:
                continue
            h_ret = total_t - t_pick
            e_it = eta.get(cell, INF)
            dcell = 0.0 if it.get("burning") else (e_it / tau if e_it < INF else 99)
            threat = 1.0 + 1.5 / (1.0 + dcell)
            if it.get("in_water"):
                threat *= 1.5
            elif wet:
                for dx, dy in NB8:
                    if (cell[0] + 2 * dx, cell[1] + 2 * dy) in wet or (cell[0] + dx, cell[1] + dy) in wet:
                        threat *= 1.2
                        break
            s = penal * v_arr * threat / (t_pick + 0.5 * max(0, h_ret - h_now) + 5)
            if s > best_s:
                best, best_s = it, s
        if best is not None:
            return ("get", best["id"])

        # ----- carrying and nothing safe to add: bank -----
        if bag:
            if home_ticks is not None:
                return ("home",)
            return ("home", True)

        # ----- empty bag: fire-crossing candidates -----
        rob_fire = self._field([(rcell, 0)], opn, burn, cost, True)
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
            t_out = ok[1] + pick
            t_back = hk[1] + drop
            need = 10 * (ok[0] + hk[0]) + 25
            if health <= need:
                continue
            start = it.get("start", v) or v
            loss = floss * start if it.get("burning") else (wloss * start if it.get("in_water") else 0.0)
            v_arr = v - loss * t_out
            if v_arr < 0.5:
                continue
            margin = 20 + 0.2 * (t_out + t_back)
            if tick + t_out + t_back + margin > end_est:
                continue
            s = v_arr / (t_out + t_back + 8 * (ok[0] + hk[0]) + 5)
            if s > fbest_s:
                fbest, fbest_s = it, s
        if fbest is not None:
            return ("get", fbest["id"], True)

        # ----- nothing to do now: wait if something may still become worth it -----
        if pending and tick + 15 < cap:
            return ("wait", 10)
        return None
```