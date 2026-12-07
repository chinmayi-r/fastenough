The recorded games show three things to fix:

- **Waiting with nothing at stake.** After banking, the previous program often stood in the safe strip for 10 to 13 decisions while items lay behind fire (rooms 111 and 113). With an empty bag, dying costs nothing that is already banked. The planner crosses fire to fetch an item in exactly that spot.
- **Going straight home when cut off.** When the robot was loaded and had no fire-free way home, it walked home through fire at once. The planner (room 103) first picks items that are a few steps away, if there is health to spare.
- **The burst flood.** Once it appears, water slows walking and drains items standing in it. Wet floor also never burns, so it stays passable.

What the new program does differently:

1. **Empty bag:** it crosses fire for any item it can probably bring back. It scores each item by value, times the chance of coming back, divided by the time it takes. It needs only a small health margin and retries a failed crossing a limited number of times.
2. **Loaded and cut off:** it picks nearby items fire-free first, while the estimated health cost of crossing home leaves a margin, then takes `("home", True)`.
3. **Flood:** it estimates when the water will reach each item from how fast the wet area has grown. It discounts items that will be wet before they are picked, and its routes count the slower wading.
4. **Kept from before:** the multi-item tour search, the fire-arrival estimate and the deadline, so it still banks once per trip.

```python
import heapq

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.cross_skip = {}
        self.hist = []
        self.prev = None
        self.sd = 0.0
        self.st = 0.0
        self.fails = 0
        self.flood_t0 = None

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                if obs.get("robot", {}).get("in_safe"):
                    return ("drop",)
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and (i.get("value") or 0) > 0
                    and i.get("cells_away") is not None and i.get("id") not in self.skip
                    and i.get("kind") != "person"]
            if todo:
                b = max(todo, key=lambda i: (i["value"], -i["cells_away"]))
                return ("get", b["id"])
            return ("wait", 10)
        except Exception:
            return ("wait", 10)

    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.fails += 1
            if last[0] == "get" and len(last) >= 2:
                if len(last) == 2:
                    self.skip.add(last[1])
                else:
                    self.cross_skip[last[1]] = self.cross_skip.get(last[1], 0) + 1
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
        wet = set(tuple(c) for c in (fl.get("wet") or [])) if fl else set()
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
        ticks_left = obs.get("ticks_left", 500)

        if bag and obs["robot"].get("in_safe"):
            return ("drop",)

        def mcost(c):
            return step * slow if c in wet else step

        # ---- fire distance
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

        # ---- water arrival estimate
        wa = {}
        if fl and wet:
            if self.flood_t0 is None:
                self.flood_t0 = tick
            lk = fl.get("leak")
            if lk is not None and len(lk) >= 2:
                leak = (lk[0], lk[1])
            else:
                leak = next(iter(wet))
            maxd = max(abs(c[0] - leak[0]) + abs(c[1] - leak[1]) for c in wet)
            Tw = (tick - self.flood_t0 + 15.0) / (maxd + 1.0)
            Tw = max(5.0, min(40.0, Tw))
            dw = {}
            q = []
            for c in wet:
                dw[c] = 0
                q.append(c)
            qi = 0
            while qi < len(q):
                c = q[qi]
                qi += 1
                for dx, dy in N4:
                    n = (c[0] + dx, c[1] + dy)
                    if n in openc and n not in burning and n not in dw:
                        dw[n] = dw[c] + 1
                        q.append(n)
            for c, d in dw.items():
                wa[c] = tick + Tw * d

        # ---- deadline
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
        deadline = tick + min(ticks_left - 2, 0.85 * share_ticks)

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
                cv = min(fa[c] - m, v - mcost(c))
                if cv > Lv.get(c, -INF):
                    Lv[c] = cv
                    heapq.heappush(pq, (-cv, c))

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
            elif c["wa"] < tp:
                v -= wloss * st * (tp - c["wa"])
            return v

        floor = []
        for it in obs["items"]:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0.05:
                continue
            if it.get("kind") == "person":
                continue
            cell = tuple(it["cell"])
            floor.append(dict(id=it["id"], cell=cell, value=it["value"],
                              start=it.get("start", it["value"]) or it["value"],
                              burning=bool(it.get("burning")),
                              water=bool(it.get("in_water")),
                              fa=fa.get(cell, INF), wa=wa.get(cell, INF),
                              cells_away=it.get("cells_away"),
                              t1=it.get("ticks_to_get")))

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
                        nf = f + (mc if b else 0.0)
                        bestd[n] = (nw, t + mc, nf)
                        heapq.heappush(pq2, (nw, t + mc, nf, n))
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
                        nf = f + (mc if b else 0.0)
                        bestd[c] = (nw, t + mc, nf)
                        heapq.heappush(pq2, (nw, t + mc, nf, c))
            return bestd

        # ---- loaded and no fire-free way home
        if bag and home.get("ticks") is None:
            Fh = fto_safe()
            back = Fh.get(rc)
            est = (2.0 * back[2] * 1.7 + 8.0) if back is not None else 999.0
            spare = health - est
            if spare > 35:
                quick = [c for c in floor
                         if c["t1"] is not None and c["t1"] <= 18 and c["id"] not in self.skip
                         and val_at(c, tick + c["t1"]) > 0.3
                         and tick + c["t1"] + (back[1] if back else 0) + drop + 10 < deadline]
                if quick:
                    b = max(quick, key=lambda c: (val_at(c, tick + c["t1"]), -c["t1"]))
                    return ("get", b["id"])
            return ("home", True)

        # ---- tour search over fire-free routes
        Dr = forward(rc)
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

        lam = total * 0.0002
        R = 40.0
        K = len(cand)
        base = bagv - lam * (home.get("ticks") or 0) if bag else 0.0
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

        # ---- bag empty: nothing banked is at stake, so try a crossing
        if not floor:
            if obs["robot"].get("in_fire"):
                return self._step_off(rc, burning, fforward)
            return None

        Fr = fforward(rc)
        Fh = fto_safe()
        pick_best = None
        for c in floor:
            if self.cross_skip.get(c["id"], 0) >= 2:
                continue
            for r in near(c["cell"], openc):
                go = Fr.get(r)
                back = Fh.get(r)
                if go is None or back is None:
                    continue
                loss = 2.0 * (go[2] * 1.3 + back[2] * 1.7) + 6.0
                if r in burning:
                    loss += 2.0 * pick
                margin = health - loss
                if margin < 8:
                    continue
                ticks = go[1] + pick + back[1] + drop
                if ticks > ticks_left - 3:
                    continue
                pen = 1.0 if tick + ticks <= deadline else 0.4
                v = val_at(c, tick + go[1] + pick)
                if v <= 0.2:
                    continue
                p = min(1.0, margin / 40.0) * pen
                sc = v * p / (ticks + 20.0)
                if pick_best is None or sc > pick_best[0]:
                    pick_best = (sc, c)
        if pick_best is not None:
            c = pick_best[1]
            if c["cells_away"] is not None and c["id"] not in self.skip:
                return ("get", c["id"])
            return ("get", c["id"], True)

        if obs["robot"].get("in_fire"):
            return self._step_off(rc, burning, fforward)
        return ("wait", 10)

    def _step_off(self, rc, burning, fforward):
        Fr = fforward(rc)
        targets = [(v[0], c) for c, v in Fr.items() if c not in burning and c != rc]
        if targets:
            targets.sort()
            return ("go", targets[0][1], True)
        return ("wait", 10)
```