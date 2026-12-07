The recorded games show four problems with the previous program:

- **It banked too often.** The planner almost always makes one long trip, fills the bag, and banks once at the end. The previous program's "protect the bag" rule sent it home with 5 to 10 value aboard (rooms 100, 102, 105, 107, 108). That cost a 45-tick walk each time and let other items burn.
- **Its first pick was greedy.** It grabbed the nearest high-value item (rooms 100, 102, 105, 106, 109). The planner instead heads first for items the fire will reach soon and gathers what lies near them.
- **Trips through fire cost health.** With 100 health, a short crossing to bank a full bag is cheap. Deaths came from trips through fire at low health (rooms 105, 106, 116).

What the new program does:

1. **It plans a whole tour and replans at every decision.** A beam search tries orders of the fire-free items and scores each tour by the value banked at the end.
2. **It predicts the fire.** Each cell gets a time when the fire should reach it, from its distance to the fire and a speed estimated from how fast the fire has grown. Wet cells never burn and block the spread.
3. **It checks deadlines.** Each trip to an item, and the final walk home, must reach its cells before the predicted fire. The bank must also happen before the estimated end of the episode, projected from how fast the burning share grows.
4. **It uses the flood.** Walking out of wet cells costs `slow`, and items in water lose value over time.
5. **It falls back carefully.** If no tour is possible, it goes home, through fire if it must. With an empty bag it only goes through fire after an item if enough health stays in reserve. If nothing is worth doing, it stops.

```python
import heapq
import math
from collections import deque

INF = float("inf")
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        costs = rules.get("costs") or {}
        self.walk = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.hist = []
        self.skip_free = set()
        self.skip_fire = set()

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    h = obs.get("home") or {}
                    if h.get("ticks") is not None:
                        return ("home",)
                    return ("home", True)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = float(obs.get("tick") or 0)
        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share") or self.end_share)
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value") or 0.0)
        health = float(obs.get("health") or 0.0)
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done", True):
            if last[0] == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif last[0] == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip_free.add(last[1])

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]

        if not bag and not floor:
            return None

        # ---------------- estimated end of the episode ----------------
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        rate = 0.0
        if tick >= 30 and share > 0:
            rate = share / tick
        for t0, s0 in self.hist:
            if t0 >= tick - 60:
                if tick - t0 >= 10:
                    rate = max(rate, (share - s0) / (tick - t0))
                break
        if tick < 30:
            rate = max(rate, 0.0016)
        rate *= 1.25
        t_end = tick + float(ticks_left)
        if rate > 0:
            t_end = min(t_end, tick + max(0.0, end_share - share) / rate)

        # ---------------- grid ----------------
        grid = obs["grid"]
        opn = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        opn |= burning
        safe_from = grid.get("safe_rows_from", 11)
        flood = obs.get("flood") or None
        wet = set()
        slow = 1.0
        wloss = 0.0
        if flood:
            wet = set(tuple(c) for c in (flood.get("wet") or []))
            slow = float(flood.get("slow") or 1.0)
            wloss = float(flood.get("item_loss_per_tick") or 0.01)
        rc = tuple(obs["robot"]["cell"])
        opn.add(rc)

        walk = self.walk

        def wt(c):
            return walk * slow if c in wet else walk

        # fire distance (fire does not enter wet cells)
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in opn and n not in wet and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        nb = max(1, len(burning))
        fs = (tick + 36.0) / (math.sqrt(nb) + 3.0)
        fs = max(6.0, min(30.0, fs))

        P = (opn - burning) | {rc}
        safe_cells = [c for c in P if c[1] >= safe_from]

        cands = []
        for it in floor:
            if it["id"] in self.skip_free:
                continue
            if it.get("ticks_to_get") is None:
                continue
            c = tuple(it["cell"])
            R = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in P:
                        R.append(n)
            if not R:
                continue
            cands.append((it, c, R))

        pick_t, drop_t, il = self.pick_t, self.drop_t, self.iloss

        def plan(alpha):
            fsa = fs * alpha
            Tf = {c: tick + d * fsa for c, d in fd.items()}

            def tf(c):
                return Tf.get(c, INF)

            def tables(src):
                D = {}
                h = []
                for c in src:
                    D[c] = 0.0
                    h.append((0.0, c))
                heapq.heapify(h)
                while h:
                    d, n = heapq.heappop(h)
                    if d > D.get(n, INF):
                        continue
                    for di, dj in NB4:
                        c = (n[0] + di, n[1] + dj)
                        if c in P:
                            nd = d + wt(c)
                            if nd < D.get(c, INF):
                                D[c] = nd
                                heapq.heappush(h, (nd, c))
                G = dict(src)
                h = [(-g, c) for c, g in G.items()]
                heapq.heapify(h)
                while h:
                    ng, n = heapq.heappop(h)
                    g = -ng
                    if g < G.get(n, -INF):
                        continue
                    for di, dj in NB4:
                        c = (n[0] + di, n[1] + dj)
                        if c in P:
                            cand = min(tf(c), g - wt(c))
                            if cand > G.get(c, -INF):
                                G[c] = cand
                                heapq.heappush(h, (-cand, c))
                return D, G

            Dh, H = tables({s: tf(s) - drop_t for s in safe_cells})
            info = {}
            for it, c, R in cands:
                D, G = tables({r: tf(r) - 0.5 * pick_t for r in R})
                info[it["id"]] = (it, c, R, D, G)

            def val_at(it, c, ta):
                v = float(it.get("value") or 0.0)
                st = float(it.get("start") or v)
                if it.get("burning"):
                    return max(0.0, v - st * il * (ta - tick))
                v2 = v
                if it.get("in_water"):
                    v2 -= st * wloss * (ta - tick)
                t_f = tf(c)
                if ta > t_f:
                    v2 -= st * il * (ta - t_f)
                return max(0.0, v2)

            def home_fin(t, p, depth0):
                if depth0:
                    if home_ticks is None:
                        return None
                    if H.get(rc, -INF) < t + 6:
                        return None
                    fin = t + float(home_ticks)
                else:
                    dh = Dh.get(p)
                    if dh is None:
                        return None
                    if H.get(p, -INF) < t + 6:
                        return None
                    fin = t + dh + drop_t
                if fin > t_end - 15:
                    return None
                return fin

            best = None  # (key, first)
            states = [(tick, rc, 0.0, frozenset(), None, True)]
            ids = list(info.keys())
            for _depth in range(len(ids) + 1):
                for (t, p, val, picked, first, d0) in states:
                    tot = bag_value + val
                    if tot <= 1e-9:
                        continue
                    fin = home_fin(t, p, d0)
                    if fin is None:
                        continue
                    key = tot - 0.001 * (fin - tick)
                    if best is None or key > best[0]:
                        best = (key, first)
                new = {}
                for (t, p, val, picked, first, d0) in states:
                    for k in ids:
                        if k in picked:
                            continue
                        it, c, R, D, G = info[k]
                        if G.get(p, -INF) < t + 4:
                            continue
                        if d0:
                            ta = t + float(it.get("ticks_to_get"))
                        else:
                            d = D.get(p)
                            if d is None:
                                continue
                            ta = t + d + pick_t
                        if ta > t_end - 20:
                            continue
                        v = val_at(it, c, ta)
                        if v <= 0.05:
                            continue
                        p2 = min(R, key=lambda r: abs(r[0] - p[0]) + abs(r[1] - p[1]))
                        np_ = picked | {k}
                        st = (ta, p2, val + v, np_, first if first is not None else k, False)
                        dk = (np_, p2)
                        sc = st[2] - 0.01 * (ta - tick)
                        old = new.get(dk)
                        if old is None or sc > old[0]:
                            new[dk] = (sc, st)
                if not new:
                    break
                lst = sorted(new.values(), key=lambda x: -x[0])
                states = [s for _, s in lst[:60]]
            return best

        best = plan(0.75)
        if (best is None or best[1] is None) and not bag:
            best = plan(1.3)

        if best is not None and best[1] is not None:
            return ("get", best[1])
        if bag:
            if home_ticks is not None:
                return ("home",)
            return ("home", True)

        # ---------------- empty bag: through fire ----------------
        if health < 55:
            return None

        def fire_dij(sources):
            dist = {}
            h = []
            for c in sources:
                cost = (1 if c in burning else 0, 0)
                if c not in dist or cost < dist[c]:
                    dist[c] = cost
                    heapq.heappush(h, (cost, c))
            while h:
                cost, c = heapq.heappop(h)
                if dist.get(c) != cost:
                    continue
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in opn:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        safe_all = [c for c in opn if c[1] >= safe_from]
        from_robot = fire_dij([rc])
        to_safe = fire_dij(safe_all)
        bestk, bests = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in opn:
                        rcs.append(n)
            go = [from_robot[n] for n in rcs if n in from_robot]
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            cost = fires * walk * self.hloss * 2.0 + 14
            if health - cost < 35:
                continue
            t_need = steps * walk + pick_t + drop_t
            if tick + t_need + 30 > t_end:
                continue
            value = float(it.get("value") or 0.0)
            if value < 1.5:
                continue
            score = value / (t_need + 5.0 + cost)
            if bests is None or score > bests:
                bestk, bests = k, score
        if bestk is not None:
            return ("get", bestk, True)
        return None
```