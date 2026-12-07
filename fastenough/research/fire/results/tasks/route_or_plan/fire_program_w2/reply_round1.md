The recorded games show four things the previous program got wrong:

- **It banked too often.** The planner fills the bag across the whole room and banks once at the end. The previous program's "protect the bag" test (9 ticks per cell of fire, a large margin) sent it home after almost every second item.
- **It took items in the wrong order.** The planner fetches first the items whose way will close soonest, usually beyond the doorway, before the fire reaches the doorway. Items near the safe strip it leaves for last. It also avoids items lying right beside the fire, where it would be trapped. The previous program took the item with the best value per time, often the nearest.
- **Its trapped behaviour was poor.** With a loaded bag and no fire-free way home, the planner picks up nearby items when the fire crossing via them costs no more than going straight home. It also crosses fire with an empty bag when the health cost is small.
- **The new program plans instead of scoring one item at a time.** It predicts when the fire reaches each cell (distance from the fire times an estimated ticks per cell, adapted from how fast the fire is growing). It then searches over whole sequences of "get" and "home" steps. Every leg must stay clear of the predicted fire with a margin that grows with how far ahead it is, and every bank must finish before the estimated end of the episode.
- It carries out the first step of the best plan. When no plan is possible it falls back: go home fire-free, use the trapped rules, try a quick fire-free grab with an empty bag, then a more cautious run through fire.

```python
import math
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.W = costs.get("ticks_per_cell", 4) or 4
        self.pick_t = costs.get("pick_ticks", 10) or 10
        self.drop_t = costs.get("drop_ticks", 5) or 5
        self.hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        self.iloss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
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
                    if h.get("ticks") is None:
                        return ("home", True)
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        W, PK, DR = self.W, self.pick_t, self.drop_t
        tick = obs.get("tick", 0) or 0
        share = float(obs.get("burning_share") or 0.0)
        grid = obs.get("grid") or {}
        burning = set(tuple(c) for c in grid.get("burning") or [])
        self.hist.append((tick, share, len(burning)))
        end_share = obs.get("end_share", self.end_share) or self.end_share
        health = obs.get("health", 100) or 0

        last, result = obs.get("last_command"), obs.get("last_result")
        bag = list(obs.get("bag") or [])
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)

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

        # ---------------- time limits ----------------
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_cap = tick + ticks_left
        t_end = float(t_cap)
        ref = None
        for t, s, n in self.hist:
            if t >= tick - 60:
                ref = (t, s)
                break
        if ref is not None and tick - ref[0] >= 20 and share > ref[1]:
            rate = (share - ref[1]) / float(tick - ref[0]) * 1.25
            if rate > 0:
                t_end = min(t_end, tick + (end_share - share) / rate)

        # ---------------- fire speed (ticks per cell of the leading edge) ----------------
        fs = 11.0
        n_now = len(burning)

        def rad(n):
            return (-1.0 + math.sqrt(max(1.0, 2.0 * n - 1.0))) / 2.0

        if n_now >= 4:
            then = None
            for t, s, n in self.hist:
                if tick - 90 <= t <= tick - 25:
                    then = (t, n)
                    break
            if then is not None:
                dr = rad(n_now) - rad(then[1])
                if dr > 0.3:
                    mean = (tick - then[0]) / dr
                    fs = max(9.0, min(18.0, 0.35 * mean))

        # ---------------- maps ----------------
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        all_floor = open_cells | burning
        passable = open_cells - burning
        safe_from = grid.get("safe_rows_from", 11)
        safe_all = [c for c in all_floor if c[1] >= safe_from]
        safe_pass = [c for c in safe_all if c in passable]

        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in all_floor and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def arr(c):
            if c in burning:
                return float(tick)
            f = fd.get(c)
            if f is None:
                f = 60
            return tick + f * fs

        def arr_item(c):
            if c in fd or c in burning:
                return arr(c)
            best = None
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in fd:
                    v = fd[n] + 1
                    if best is None or v < best:
                        best = v
            if best is None:
                best = 60
            return tick + best * fs

        def bfs(seeds):
            dist = {}
            q = deque()
            for s in seeds:
                if s not in dist:
                    dist[s] = 0
                    q.append(s)
            while q:
                c = q.popleft()
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in passable and n not in dist:
                        dist[n] = dist[c] + 1
                        q.append(n)
            return dist

        def reach(c, cells):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in cells:
                        out.append(n)
            return out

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
                    if n in all_floor:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        rc = tuple(obs["robot"]["cell"])
        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---------------- trapped with a bag ----------------
        if bag and ht is None:
            return self._trapped(obs, floor, rc, health, tick, t_end, burning, all_floor,
                                 safe_all, fire_dij, reach)

        if bag and health < 30:
            return ("home",)

        dhome = bfs(safe_pass)

        # ---------------- plan ----------------
        plan_items = [None]
        for it in floor:
            if it.get("ticks_to_get") is None or it["id"] in self.skip_free:
                continue
            plan_items.append(it)
        m = len(plan_items) - 1

        best_first = None
        if m > 0 or bag:
            H = m + 1
            dists = [bfs([rc])]
            reaches = [None]
            for b in range(1, m + 1):
                c = tuple(plan_items[b]["cell"])
                dists.append(bfs([c]))
                reaches.append(reach(c, passable))
            dists.append(dhome)

            def leg(dist, rlist):
                best = None
                for r in rlist:
                    if r in dist:
                        key = (dist[r], -arr(r))
                        if best is None or key < best[0]:
                            best = (key, r)
                if best is None:
                    return None
                r = best[1]
                d = dist[r]
                slack = arr(r) - W * d - PK
                cur = r
                guard = 0
                while dist[cur] > 0 and guard < 400:
                    guard += 1
                    nxt, na = None, None
                    for di, dj in NB4:
                        n = (cur[0] + di, cur[1] + dj)
                        if dist.get(n) == dist[cur] - 1:
                            a = arr(n)
                            if nxt is None or a > na:
                                nxt, na = n, a
                    if nxt is None:
                        break
                    cur = nxt
                    if dist[cur] > 0:
                        slack = min(slack, na - W * dist[cur])
                return d, slack

            def home_leg(st, include_start):
                if st in dhome:
                    D = dhome[st]
                    cur = st
                else:
                    nb = [(st[0] + di, st[1] + dj) for di, dj in NB4]
                    nb = [n for n in nb if n in dhome]
                    if not nb:
                        return None
                    cur = min(nb, key=lambda n: (dhome[n], -arr(n)))
                    D = dhome[cur] + 1
                    include_start = True
                slack = 1e9
                first = True
                guard = 0
                while guard < 400:
                    guard += 1
                    s = D - dhome[cur]
                    v = arr(cur) - W * s
                    if dhome[cur] == 0:
                        v -= DR
                    if not first or include_start:
                        slack = min(slack, v)
                    first = False
                    if dhome[cur] == 0:
                        break
                    nxt, na = None, None
                    for di, dj in NB4:
                        n = (cur[0] + di, cur[1] + dj)
                        if dhome.get(n) == dhome[cur] - 1:
                            a = arr(n)
                            if nxt is None or a > na:
                                nxt, na = n, a
                    if nxt is None:
                        return None
                    cur = nxt
                return D, slack

            L = {}
            for a in list(range(0, m + 1)) + [H]:
                for b in range(1, m + 1):
                    if a == b:
                        continue
                    L[(a, b)] = leg(dists[a], reaches[b])
            Hm = {0: home_leg(rc, rc in passable)}
            for b in range(1, m + 1):
                Hm[b] = home_leg(tuple(plan_items[b]["cell"]), True)

            arr_it = [None] + [(float(tick) if plan_items[b].get("burning")
                                else arr_item(tuple(plan_items[b]["cell"])))
                               for b in range(1, m + 1)]

            def val(b, tp):
                it = plan_items[b]
                v0 = float(it.get("value") or 0.0)
                st = float(it.get("start") or v0)
                return v0 - st * self.iloss * max(0.0, tp - max(tick, arr_it[b]))

            def m_item(t):
                return 2.0 + 0.08 * (t - tick)

            def m_home(t):
                return 5.0 + 0.12 * (t - tick)

            best_val = 0.0
            K = 50
            frontier = [(0.0, float(tick), 0, bag_value, 0.0, 0, None)]
            for depth in range(2 * m + 3):
                new = {}
                for (rk, t, pos, bagv, banked, mask, first) in frontier:
                    if bagv > 1e-9 and pos != H:
                        hl = Hm.get(pos)
                        if hl is not None:
                            hd, hs = hl
                            td = t + W * hd + DR
                            if (t + m_home(t) < hs and td + 3 + 0.03 * (td - tick) <= t_end
                                    and td <= t_cap - 1):
                                nbk = banked + bagv * (1.0 - 0.0001 * (td - tick))
                                f = first or ("home",)
                                if nbk > best_val + 1e-9:
                                    best_val, best_first = nbk, f
                                key = (H, mask, False)
                                r2 = nbk - 0.0005 * (td - tick)
                                old = new.get(key)
                                if old is None or r2 > old[0]:
                                    new[key] = (r2, td, H, 0.0, nbk, mask, f)
                    for b in range(1, m + 1):
                        bit = 1 << b
                        if mask & bit:
                            continue
                        lg = L.get((pos, b))
                        if lg is None:
                            continue
                        d, sl = lg
                        if t + m_item(t) >= sl:
                            continue
                        tp = t + W * d + PK
                        if tp >= t_cap - 5:
                            continue
                        v = val(b, tp)
                        if v <= 0.05:
                            continue
                        f = first or ("get", plan_items[b]["id"])
                        nbag = bagv + v
                        r2 = banked + 0.9 * nbag - 0.0005 * (tp - tick)
                        key = (b, mask | bit, True)
                        old = new.get(key)
                        if old is None or r2 > old[0]:
                            new[key] = (r2, tp, b, nbag, banked, mask | bit, f)
                if not new:
                    break
                frontier = sorted(new.values(), key=lambda s: -s[0])[:K]

        if best_first is not None:
            return best_first

        if bag:
            return ("home",)

        # ---------------- empty bag, no safe plan: quick fire-free grab ----------------
        if health >= 40:
            best, bs = None, None
            for it in floor:
                k = it["id"]
                tg = it.get("ticks_to_get")
                if tg is None or k in self.skip_free:
                    continue
                v = float(it.get("value") or 0.0)
                if v < 0.5:
                    continue
                c = tuple(it["cell"])
                hd = [dhome[n] for n in reach(c, passable) if n in dhome]
                back = (min(hd) * W + DR) if hd else 60
                if tick + tg + back + 10 > t_end:
                    continue
                sc = v / (tg + back + 20.0)
                if bs is None or sc > bs:
                    best, bs = k, sc
            if best is not None:
                return ("get", best)

        # ---------------- empty bag: through fire ----------------
        if health < 50:
            return None
        from_robot = fire_dij([rc])
        to_safe = fire_dij(safe_all)
        best, bs = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            v = float(it.get("value") or 0.0)
            if v < 1.5:
                continue
            c = tuple(it["cell"])
            rcs = reach(c, all_floor)
            go = [from_robot[n] for n in rcs if n in from_robot]
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            t_need = steps * W + PK + DR
            cost = (fires + steps * W / (3.0 * fs)) * W * self.hloss * 1.5 + 10
            if health - cost < 30:
                continue
            if tick + t_need + 20 > t_end:
                continue
            sc = v / (t_need + 5.0 + cost)
            if bs is None or sc > bs:
                best, bs = k, sc
        if best is not None:
            return ("get", best, True)
        return None

    # ------------------------------------------------------------------
    def _trapped(self, obs, floor, rc, health, tick, t_end, burning, all_floor,
                 safe_all, fire_dij, reach):
        W = self.W
        to_safe = fire_dij(safe_all)
        hf = to_safe.get(rc)
        if hf is None:
            return ("home", True)
        from_robot = None
        best, bs = None, None
        for it in floor:
            k = it["id"]
            v = float(it.get("value") or 0.0)
            c = tuple(it["cell"])
            rcs = reach(c, all_floor)
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not back:
                continue
            b = min(back)
            tg = it.get("ticks_to_get")
            if tg is not None and k not in self.skip_free:
                if v < 0.8 or tg > 45:
                    continue
                if b[0] > hf[0]:
                    continue
                if health - 16 * b[0] - 20 < 15:
                    continue
                if tick + tg + b[1] * W + 10 > t_end:
                    continue
                sc = v / (tg + 10.0)
                if bs is None or sc > bs:
                    best, bs = ("get", k), sc
            elif k not in self.skip_fire and v >= 2.0:
                if from_robot is None:
                    from_robot = fire_dij([rc])
                go = [from_robot[n] for n in rcs if n in from_robot]
                if not go:
                    continue
                g = min(go)
                if g[0] + b[0] > hf[0]:
                    continue
                if health - 16 * (g[0] + b[0]) - 20 < 15:
                    continue
                steps = g[1] + b[1]
                if tick + steps * W + 25 > t_end:
                    continue
                sc = v / (steps * W + 30.0)
                if bs is None or sc > bs:
                    best, bs = ("get", k, True), sc
        if best is not None:
            return best
        return ("home", True)
```