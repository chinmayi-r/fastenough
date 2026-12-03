The planner's games show three things the previous program got wrong:
- **Order of fetching.** The planner fetches first the items the fire will reach first, often the far ones beyond the partition. It leaves items near the safe strip for the walk back, and it banks once at the end. The previous program took the nearest valuable item (rooms 101, 102, 105, 106) and walked into a fire that was about to reach it (rooms 100, 109).
- **Banking too early.** The previous program's fixed fire speed of 9 ticks per cell made its home rule fire too soon. It left loaded with 1 or 2 items, then paid the long walk back (rooms 100, 102, 105, 107, 108).
- **Fire crossings.** Crossings were worth it when cheap, but deaths came from going in with little health to spare.

What this program does differently:
- It estimates fire speed from how far the fire has actually spread since it was first seen. It estimates the end tick from the burning share.
- It computes each cell's fire arrival time, and the latest time it can leave a cell and still reach each item, or the safe strip, ahead of the fire.
- It searches over orders of item picks and banks, up to a node limit, and maximises expected banked value. Every pick and every bank is weighted by a probability that grows with its safety margin. That margin is allowed to be wider for events further in the future.
- **Burst task:** after the pipe bursts, it reads the wet cells. Wet cells block the fire in its spread model and make walking slower. Items standing in water lose value over time in its estimates.
- The search moves to the far, threatened items first, adds nearby items on the way, and banks when the risk to the bag outweighs what more items would add.
- It only crosses fire with an empty bag, plenty of health, and an item worth at least 2.

```python
import heapq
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
        self.src = None
        self.t0 = None
        self.fails = {}
        self.fire_fails = set()
        self.errors = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            self.errors += 1
            if self.errors > 20:
                return None
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = float(obs.get("tick") or 0)
        share = float(obs.get("burning_share") or 0.0)
        end_share = float(obs.get("end_share") or self.end_share)
        tl = obs.get("ticks_left")
        if tl is None:
            tl = 500 - tick
        cap = tick + float(tl)

        grid = obs["grid"]
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        cells = open_cells | burning
        safe_from = grid.get("safe_rows_from", 11)

        flood = obs.get("flood") or None
        wet = set()
        slow = 1.0
        wloss = 0.0
        if flood:
            wet = set(tuple(c) for c in flood.get("wet") or [])
            slow = float(flood.get("slow") or 1.0)
            wloss = float(flood.get("item_loss_per_tick") or 0.0)

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value") or 0.0)
        health = float(obs.get("health") or 0.0)

        # ---------------- what happened last ----------------
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and res is not None and not res.get("done", True):
            if last[0] == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif last[0] == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.fire_fails.add(k)
                else:
                    self.fails[k] = self.fails.get(k, 0) + 1

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and float(it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

        home = obs.get("home") or {}
        if bag and home.get("ticks") is None:
            return ("home", True)

        # ---------------- fire speed estimate ----------------
        if self.src is None and burning:
            self.src = set(burning)
            self.t0 = tick
        fs = 10.0
        if self.src:
            d = {}
            dq = deque()
            for c in self.src:
                d[c] = 0
                dq.append(c)
            while dq:
                c = dq.popleft()
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in cells and n not in d:
                        d[n] = d[c] + 1
                        dq.append(n)
            r = 0
            for c in burning:
                v = d.get(c, 0)
                if v > r:
                    r = v
            if r >= 1 and tick > self.t0:
                est = (tick - self.t0) / float(r)
                est = min(30.0, max(4.0, est))
                w = min(1.0, r / 4.0)
                fs = (1.0 - w) * 10.0 + w * est

        # ---------------- end of episode estimate ----------------
        rates = []
        if self.t0 is not None and tick > self.t0 + 5 and share > 0:
            rates.append(share / (tick - self.t0))
        old = None
        for tt, ss in self.hist:
            if tt >= tick - 60:
                old = (tt, ss)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rates.append((share - old[1]) / (tick - old[0]))
        self.hist.append((tick, share))
        t_share = INF
        if rates:
            rate = max(rates) * 1.1
            if rate > 0:
                t_share = tick + max(0.0, end_share - share) / rate

        # ---------------- fire distance ----------------
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in cells and n not in fd and n not in wet:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def arrv(c):
            if c == rc:
                return INF
            if c in wet:
                return INF
            v = fd.get(c)
            if v is None:
                return INF
            return tick + v * fs

        walk_cells = (open_cells - burning) | {rc}
        walk = self.walk

        def wcost(c):
            return walk * slow if c in wet else walk

        def rdij(targets):
            dist = {}
            org = {}
            h = []
            for c in targets:
                if c in walk_cells and c not in dist:
                    dist[c] = 0.0
                    org[c] = c
                    h.append((0.0, c))
            heapq.heapify(h)
            while h:
                dv, c = heapq.heappop(h)
                if dv > dist.get(c, INF):
                    continue
                for di, dj in NB4:
                    u = (c[0] + di, c[1] + dj)
                    if u in walk_cells:
                        nd = dv + wcost(u)
                        if nd < dist.get(u, INF):
                            dist[u] = nd
                            org[u] = org[c]
                            heapq.heappush(h, (nd, u))
            return dist, org

        def latest(targets):
            L = {}
            h = []
            for c in targets:
                if c in walk_cells:
                    v = arrv(c)
                    if v > L.get(c, -INF):
                        L[c] = v
                        h.append((-v, c))
            heapq.heapify(h)
            while h:
                nv, c = heapq.heappop(h)
                v = -nv
                if v < L.get(c, -INF):
                    continue
                for di, dj in NB4:
                    u = (c[0] + di, c[1] + dj)
                    if u in walk_cells:
                        cand = min(arrv(u), v - wcost(u))
                        if cand > L.get(u, -INF):
                            L[u] = cand
                            heapq.heappush(h, (-cand, u))
            return L

        safe = [c for c in walk_cells if c[1] >= safe_from]
        H, OH = rdij(safe)
        LH = latest(safe)

        # ---------------- item data ----------------
        infos = {}
        for it in floor:
            k = it["id"]
            if it.get("ticks_to_get") is None or self.fails.get(k, 0) >= 2:
                continue
            c = tuple(it["cell"])
            reach = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in walk_cells:
                        reach.append(n)
            if not reach:
                continue
            D, O = rdij(reach)
            if rc not in D:
                continue
            L = latest(reach)
            cur = float(it.get("value") or 0.0)
            start = float(it.get("start") or cur)
            if it.get("burning"):
                tb = tick
            elif c in wet:
                tb = INF
            elif c in fd:
                tb = tick + fd[c] * fs
            else:
                tb = INF
            iw = bool(it.get("in_water"))
            infos[k] = (D, O, L, cur, start, tb, iw)

        iloss = self.iloss
        pick_t = self.pick_t
        drop_t = self.drop_t

        def value_at(k, t):
            D, O, L, cur, start, tb, iw = infos[k]
            v = cur
            if tb < INF:
                v -= start * iloss * max(0.0, t - max(tb, tick))
            if iw and wloss > 0:
                v -= start * wloss * max(0.0, t - tick)
            return v if v > 0 else 0.0

        def prob(slack, dt):
            sig = 6.0 + 0.3 * max(0.0, dt)
            p = 0.5 + slack / (2.0 * sig)
            if p != p:
                return 0.0
            if p < 0:
                return 0.0
            if p > 1:
                return 1.0
            return p

        def pend(th):
            if th > cap - 1:
                return 0.0
            if t_share == INF:
                return 1.0
            return prob(t_share - th, th - tick)

        eps = 0.001
        limit = 8000
        best = {"score": (0.0 if not bag else -INF), "act": None}
        cnt = [0]

        def dfs(pos, t, rem, bag_ev, bag_n, banked, first):
            cnt[0] += 1
            ub = banked + bag_ev
            for k in rem:
                ub += infos[k][3]
            if ub - eps * (t - tick) <= best["score"]:
                return
            if bag_n > 0 and pos in H:
                th = t + H[pos] + drop_t
                ph = prob(LH.get(pos, -INF) - t, th - tick) * pend(th)
                nb = banked + bag_ev * ph
                act = first if first is not None else ("home",)
                sc = nb - eps * (th - tick)
                if sc > best["score"]:
                    best["score"] = sc
                    best["act"] = act
                if rem and cnt[0] < limit and ph > 0.05 and pos in OH:
                    dfs(OH[pos], th, rem, 0.0, 0, nb, act)
            if cnt[0] >= limit:
                return
            children = []
            for k in rem:
                D, O, L, cur, start, tb, iw = infos[k]
                d = D.get(pos)
                if d is None:
                    continue
                ta = t + d
                tp = ta + pick_t
                if tp > cap - drop_t - 1:
                    continue
                p = prob(L.get(pos, -INF) - t, ta - tick)
                if p < 0.05:
                    continue
                ev = value_at(k, tp) * p
                if ev < 0.02:
                    continue
                children.append((ev / (tp - t + 1.0), k, O[pos], tp, ev))
            children.sort(key=lambda x: -x[0])
            for _, k, np_, tp, ev in children:
                if cnt[0] >= limit:
                    return
                rem2 = tuple(x for x in rem if x != k)
                act = first if first is not None else ("get", k)
                dfs(np_, tp, rem2, bag_ev + ev, bag_n + 1, banked, act)

        dfs(rc, tick, tuple(infos.keys()), bag_value if bag else 0.0,
            len(bag), 0.0, None)

        act = best["act"]
        if bag:
            if act is not None:
                return act
            return ("home",)
        if act is not None and best["score"] > 0.05:
            return act

        # ---------------- empty bag: through fire ----------------
        t_end = min(cap, t_share)
        if health >= 50:
            def fire_dij(sources):
                dist = {}
                h = []
                for c in sources:
                    if c in cells:
                        cost = (1 if c in burning else 0, 0)
                        if c not in dist or cost < dist[c]:
                            dist[c] = cost
                            h.append((cost, c))
                heapq.heapify(h)
                while h:
                    cost, c = heapq.heappop(h)
                    if dist.get(c) != cost:
                        continue
                    for di, dj in NB4:
                        n = (c[0] + di, c[1] + dj)
                        if n in cells:
                            nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                            if n not in dist or nc < dist[n]:
                                dist[n] = nc
                                heapq.heappush(h, (nc, n))
                return dist

            from_robot = fire_dij([rc])
            to_safe = fire_dij([c for c in cells if c[1] >= safe_from])
            bk, bs = None, None
            for it in floor:
                k = it["id"]
                if k in self.fire_fails:
                    continue
                if k in infos:
                    continue
                c = tuple(it["cell"])
                rcs = []
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        n = (c[0] + di, c[1] + dj)
                        if n in cells:
                            rcs.append(n)
                go = [from_robot[n] for n in rcs if n in from_robot]
                back = [to_safe[n] for n in rcs if n in to_safe]
                if not go or not back:
                    continue
                g, b = min(go), min(back)
                fires = g[0] + b[0]
                steps = g[1] + b[1]
                cost = fires * walk * self.hloss * 1.8 + 12
                if health - cost < 30:
                    continue
                t_need = steps * walk * max(1.0, slow if wet else 1.0) + pick_t + drop_t
                if tick + t_need + 25 > t_end:
                    continue
                value = float(it.get("value") or 0.0)
                start = float(it.get("start") or value)
                if it.get("burning"):
                    value -= start * iloss * g[1] * walk
                if value < 2.0:
                    continue
                sc = value / (t_need + 5.0 + cost)
                if bs is None or sc > bs:
                    bk, bs = k, sc
            if bk is not None:
                return ("get", bk, True)

        if cap - tick > 15 and any(float(it.get("value") or 0) > 0.05 for it in floor):
            return ("wait", 10)
        return None
```