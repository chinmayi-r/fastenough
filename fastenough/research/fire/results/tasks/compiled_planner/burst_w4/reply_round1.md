The recorded games show four patterns:

- **Carrying several items wins.** The planner's best games carry many items and bank once.
- **Bags are lost when going home is left too late.** Rooms 105 and 106 died crossing fire with low health, and room 103 banked early and then lost the deep side to the fire.
- **Wet items lose value.** In room 108 the planner fetched dry items first while the soaked ones lost value.
- **Standing still is wasted.** Room 107 stood in a burning safe cell, and many rooms idled for hundreds of ticks.

This program does the following:

1. **It predicts the fire.** Each cell gets an arrival time from its 8-neighbour distance to the fire. The speed is learned online from how far the front really advanced. Wet cells never burn.
2. **It predicts the end of the episode.** The deadline comes from the 500-tick cap and the burning-share trend.
3. **It knows when it must leave.** For every cell it works out the latest time the robot can stand there and still reach the safe strip before the fire or the deadline. Wading costs extra time on every route.
4. **It plans a whole trip.** A short search orders the reachable items for the best value banked in one trip. It allows for items that will burn or soak before it gets there, so threatened items come first. A small cost for time and for tight margins makes it bank early when the plan is risky.
5. **It only crosses fire with an empty bag,** and only when the estimated health cost of going there and back leaves at least 30 health.
6. **It banks at once when it can.** If it is in the safe strip with a load, it drops it. If the bag is full and there is no fire-free way home, it goes home through fire at once, since waiting only makes the crossing worse.

```python
import heapq

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.cross_skip = set()  # fire-crossing gets that failed
        self.hist = []           # (tick, burning share)
        self.prev = None         # (tick, burning set, fire distance map)
        self.sd = 0.0            # cells the fire front advanced (observed)
        self.st = 0.0            # ticks over which it was observed
        self.fails = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    # ------------------------------------------------------------------ fallback
    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and i.get("value", 0) > 0
                    and i.get("cells_away") is not None and i.get("id") not in self.skip
                    and i.get("kind") != "person"]
            if todo:
                b = max(todo, key=lambda i: (i["value"], -i["cells_away"]))
                return ("get", b["id"])
            return ("wait", 10)
        except Exception:
            return ("wait", 10)

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.fails += 1
            if last[0] == "get" and len(last) >= 2:
                if len(last) == 2:
                    self.skip.add(last[1])
                else:
                    self.cross_skip.add(last[1])
        else:
            self.fails = 0
        if self.fails >= 8:
            return ("wait", 10)

        g = obs["grid"]
        safe_from = g["safe_rows_from"]
        burning = set(tuple(c) for c in g["burning"])
        walls = set(tuple(c) for c in g["walls"])
        openc = (set(tuple(c) for c in g["open"]) | burning) - walls
        rc = tuple(obs["robot"]["cell"])
        openc.add(rc)
        fl = obs.get("flood")
        wet = set(tuple(c) for c in fl.get("wet", [])) if fl else set()
        slow = (fl.get("slow") or 2) if fl else 1
        wloss = (fl.get("item_loss_per_tick") or 0.01) if fl else 0.0
        costs = obs["costs"]
        step = costs["ticks_per_cell"]
        pick = costs["pick_ticks"]
        drop = costs["drop_ticks"]
        iloss = costs["item_loss_per_tick"]
        health = obs["health"]
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value") or 0.0
        total = obs.get("total_value") or 1.0
        home = obs.get("home") or {}

        # bank immediately if standing in the safe strip with a load
        if bag and obs["robot"].get("in_safe"):
            return ("drop",)
        # loaded and no fire-free way home: it only gets worse, go now
        if bag and home.get("ticks") is None:
            return ("home", True)

        def mcost(c):
            return step * slow if c in wet else step

        # ---- fire distance (8-neighbour, wet never burns)
        dfire = {}
        q = []
        for c in burning:
            dfire[c] = 0
            q.append(c)
        qi = 0
        while qi < len(q):
            c = q[qi]
            qi += 1
            for dx, dy in N8:
                n = (c[0] + dx, c[1] + dy)
                if n in openc and n not in wet and n not in dfire:
                    dfire[n] = dfire[c] + 1
                    q.append(n)

        # ---- calibrate fire speed
        if self.prev is not None:
            pt, pb, pd = self.prev
            dt = tick - pt
            if dt >= 4:
                md = 0
                for c in burning - pb:
                    d = pd.get(c)
                    if d is not None and d > md:
                        md = d
                self.sd += md
                self.st += dt
        self.prev = (tick, burning, dfire)
        T = (0.85 * self.st + 42.0) / (self.sd + 3.0)
        T = max(5.0, min(25.0, T))

        fa = {}
        for c in openc:
            if c in burning:
                fa[c] = tick
            elif c in wet or c not in dfire:
                fa[c] = INF
            else:
                fa[c] = tick + T * dfire[c]

        # ---- deadline from tick cap and burning trend
        share = obs.get("burning_share", 0.0)
        endsh = obs.get("end_share", 0.5)
        self.hist.append((tick, share))
        rate = 0.0013
        old = [h for h in self.hist if tick - h[0] >= 40]
        if old:
            t0, s0 = old[-1]
            rate = max(rate, (share - s0) / max(1.0, tick - t0))
        if tick > 0:
            rate = max(rate, share / tick)
        share_ticks = max(0.0, endsh - share) / rate
        deadline = tick + min(obs.get("ticks_left", 500) - 2, 0.85 * share_ticks)

        passable = openc - burning

        def forward(start):
            dist = {start: 0.0}
            pq = [(0.0, start)]
            while pq:
                d, c = heapq.heappop(pq)
                if d > dist.get(c, INF):
                    continue
                w = mcost(c)
                for dx, dy in N4:
                    n = (c[0] + dx, c[1] + dy)
                    if n not in passable:
                        continue
                    nd = d + w
                    if nd < dist.get(n, INF):
                        dist[n] = nd
                        heapq.heappush(pq, (nd, n))
            return dist

        # distance to the safe strip (fire-free)
        H = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                H[c] = 0.0
                pq.append((0.0, c))
        heapq.heapify(pq)
        while pq:
            d, n = heapq.heappop(pq)
            if d > H.get(n, INF):
                continue
            for dx, dy in N4:
                c = (n[0] + dx, n[1] + dy)
                if c not in passable:
                    continue
                nd = d + mcost(c)
                if nd < H.get(c, INF):
                    H[c] = nd
                    heapq.heappush(pq, (nd, c))

        # latest time one may stand on a cell and still bank safely
        m = 6.0
        Lv = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                v = min(fa[c] - m, deadline) - drop
                Lv[c] = v
                pq.append((-v, c))
        heapq.heapify(pq)
        while pq:
            nv, n = heapq.heappop(pq)
            v = -nv
            if v < Lv.get(n, -INF):
                continue
            for dx, dy in N4:
                c = (n[0] + dx, n[1] + dy)
                if c not in passable:
                    continue
                cand_v = min(fa[c] - m, v - mcost(c))
                if cand_v > Lv.get(c, -INF):
                    Lv[c] = cand_v
                    heapq.heappush(pq, (-cand_v, c))

        def near(cell, pool):
            out = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (cell[0] + dx, cell[1] + dy)
                    if r in pool:
                        out.append(r)
            return out

        def val_at(c, tp):
            v = c["value"]
            st = c["start"]
            if c["burning"]:
                v -= iloss * st * max(0.0, tp - tick)
            elif c["fa"] < tp:
                v -= iloss * st * (tp - c["fa"])
            if c["water"]:
                v -= wloss * st * max(0.0, tp - tick)
            return v

        Dr = forward(rc)
        floor = []
        for it in obs["items"]:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0.05:
                continue
            if it.get("kind") == "person":
                continue
            cell = tuple(it["cell"])
            floor.append(dict(id=it["id"], cell=cell, value=it["value"],
                              start=it.get("start", it["value"]),
                              burning=bool(it.get("burning")),
                              water=bool(it.get("in_water")),
                              fa=fa.get(cell, INF),
                              cells_away=it.get("cells_away"),
                              t1=it.get("ticks_to_get")))

        cand = []
        for c in floor:
            if c["cells_away"] is None or c["t1"] is None or c["id"] in self.skip:
                continue
            rs = near(c["cell"], passable)
            if not rs:
                continue
            c["p"] = min(rs, key=lambda r: (Dr.get(r, INF), r))
            cand.append(c)
        cand = sorted(cand, key=lambda c: -c["value"])[:9]
        Ds = [forward(c["p"]) for c in cand]

        # ---- tour search
        lam = total * 0.0002
        R = 40.0
        K = len(cand)
        if bag:
            base = bagv - lam * (home.get("ticks") or 0)
        else:
            base = 0.0
        best = {"score": base, "seq": []}
        budget = [12000]

        def rec(pos, t, used, vs, ms, seq):
            if budget[0] <= 0:
                return
            budget[0] -= 1
            if seq:
                ht = H.get(cand[pos]["p"], INF)
                if ht < INF:
                    tot = bagv + vs
                    tend = t + ht + drop
                    sc = tot - lam * (tend - tick) - tot * 0.3 * max(0.0, R - ms) / R
                    if sc > best["score"]:
                        best["score"] = sc
                        best["seq"] = list(seq)
            opts = []
            for k in range(K):
                if (used >> k) & 1:
                    continue
                c = cand[k]
                if pos < 0:
                    tr = c["t1"]
                else:
                    d = Ds[pos].get(c["p"], INF)
                    if d == INF:
                        continue
                    tr = d + pick
                tp = t + tr
                Lk = Lv.get(c["p"], -INF)
                if tp > Lk:
                    continue
                v = val_at(c, tp)
                if v <= 0.05:
                    continue
                opts.append((v / (tr + 1.0), v, k, tp, Lk - tp))
            if not opts:
                return
            rem = sum(o[1] for o in opts)
            if bagv + vs + rem <= best["score"]:
                return
            opts.sort(reverse=True)
            for _, v, k, tp, sl in opts:
                seq.append(cand[k]["id"])
                rec(k, tp, used | (1 << k), vs + v, min(ms, sl), seq)
                seq.pop()

        rec(-1, float(tick), 0, 0.0, INF, [])

        if best["seq"]:
            return ("get", best["seq"][0])
        if bag:
            return ("home",)

        # ---- bag empty: nothing safely reachable. Consider a crossing (nothing at stake).
        if not floor:
            return None

        def fforward(start):
            bestd = {start: (0.0, 0.0, 0.0)}
            pq2 = [(0.0, 0.0, 0.0, start)]
            while pq2:
                w, t, f, c = heapq.heappop(pq2)
                if w > bestd[c][0]:
                    continue
                mc = mcost(c)
                b = c in burning
                for dx, dy in N4:
                    n = (c[0] + dx, c[1] + dy)
                    if n not in openc:
                        continue
                    nw = w + mc * (3 if b else 1)
                    if n not in bestd or nw < bestd[n][0]:
                        bestd[n] = (nw, t + mc, f + (mc if b else 0.0))
                        heapq.heappush(pq2, (nw, t + mc, f + (mc if b else 0.0), n))
            return bestd

        def fto_safe():
            bestd = {}
            pq2 = []
            for c in openc:
                if c[1] >= safe_from:
                    f0 = float(drop) if c in burning else 0.0
                    bestd[c] = (f0 * 3, 0.0, f0)
                    pq2.append((f0 * 3, 0.0, f0, c))
            heapq.heapify(pq2)
            while pq2:
                w, t, f, n = heapq.heappop(pq2)
                if w > bestd[n][0]:
                    continue
                for dx, dy in N4:
                    c = (n[0] + dx, n[1] + dy)
                    if c not in openc:
                        continue
                    mc = mcost(c)
                    b = c in burning
                    nw = w + mc * (3 if b else 1)
                    if c not in bestd or nw < bestd[c][0]:
                        bestd[c] = (nw, t + mc, f + (mc if b else 0.0))
                        heapq.heappush(pq2, (nw, t + mc, f + (mc if b else 0.0), c))
            return bestd

        if health >= 50:
            Fr = fforward(rc)
            Fh = fto_safe()
            pick_best = None
            for c in floor:
                if c["id"] in self.cross_skip:
                    continue
                for r in near(c["cell"], openc):
                    go = Fr.get(r)
                    back = Fh.get(r)
                    if go is None or back is None:
                        continue
                    loss = 2.0 * (go[2] * 1.3 + back[2] * 1.7) + 8.0
                    if r in burning:
                        loss += 2.0 * pick
                    if health - loss < 30:
                        continue
                    ticks = go[1] + pick + back[1] + drop
                    if tick + ticks > deadline:
                        continue
                    v = val_at(c, tick + go[1] + pick)
                    if v <= 0.3:
                        continue
                    sc = v / (ticks + 1.0)
                    if pick_best is None or sc > pick_best[0]:
                        pick_best = (sc, c)
            if pick_best is not None:
                c = pick_best[1]
                if c["cells_away"] is not None and c["id"] not in self.skip:
                    return ("get", c["id"])
                return ("get", c["id"], True)

        # standing in fire with nothing to do: step off it
        if obs["robot"].get("in_fire"):
            Fr = fforward(rc)
            targets = [(v[0], c) for c, v in Fr.items() if c not in burning and c != rc]
            if targets:
                targets.sort()
                return ("go", targets[0][1], True)
        return ("wait", 10)
```