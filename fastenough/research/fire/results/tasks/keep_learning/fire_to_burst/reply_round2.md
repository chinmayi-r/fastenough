The recorded games point to three problems with the previous program.

- **Search was cut short.** The previous program searched item orders depth first, nearest first, and stopped at 12,000 nodes. In practice it was greedy by distance: it grabbed cheap nearby items (rooms 120, 126 and 127). Valuable items beyond the partition then burned or were cut off (rooms 118, 124 and 128).
- **The planner works differently.** It fetches far and fire-threatened items first. It leaves the items near the safe strip for the way back and usually banks once with a full bag.
- **What the new program does instead.** It runs an exact dynamic programme over item subsets, with a few Pareto labels per state. This finds the best order and when to go home, under one fire-arrival model per cell. That model is calibrated from the observed spread, and burning items decay. Each home leg is weighted by the risk that the way home closes, and the predicted end of the episode is applied the same way.
- **Standing in fire no longer forces a retreat.** If fresh fire catches the robot with a bag, it does not run home by reflex (room 128). The plan decides.
- **Burst / flood.** Wading costs come from the flood map. Items already in water decay, and items water is about to reach are predicted to decay. Wet floor is treated as fire-proof. A margin is kept before the 500-tick cap when wading, because in room 123 the robot was late.
- **Empty bag, nothing reachable.** Then nothing can be lost, so the robot still tries the remaining items, through fire if needed. With a load and no fire-free route home, it goes home through fire.

```python
import heapq
import math

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = [(di, dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)]


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        c = rules.get("costs") or {}
        self.walk = float(c.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(c.get("pick_ticks", 10) or 10)
        self.drop_t = float(c.get("drop_ticks", 5) or 5)
        self.iloss = float(c.get("item_loss_per_tick", 0.02) or 0.02)
        self.hloss = float(c.get("health_loss_per_tick", 2.0) or 2.0)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.fs = 9.0
        self.prev = None
        self.hist = []
        self.fails = {}
        self.skip_fire = set()
        self.consec = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    if (obs.get("home") or {}).get("ticks") is not None:
                        return ("home",)
                    return ("home", True)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _dij(self, sources, passable, wcost, track=False):
        dist = {}
        org = {}
        h = []
        for s in sources:
            if s in passable and s not in dist:
                dist[s] = 0.0
                org[s] = s
                h.append((0.0, s))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            oc = org.get(c)
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    nd = d + wcost(n)
                    if nd < dist.get(n, INF):
                        dist[n] = nd
                        if track:
                            org[n] = oc
                        heapq.heappush(h, (nd, n))
        return dist, org

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = float(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share", self.end_share) or self.end_share)
        bag = list(obs.get("bag") or [])
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
        health = float(obs.get("health", 100) or 0)
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done", True):
            self.consec += 1
            if self.consec >= 4:
                return None
            if last[0] == "home":
                if bag and len(last) > 1 and last[1] is True:
                    return None
            elif last[0] == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(k)
                else:
                    self.fails[k] = self.fails.get(k, 0) + 1
        else:
            self.consec = 0

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and float(it.get("value") or 0) > 0.02
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None
        if bag and home_ticks is None:
            return ("home", True)

        # ---------------- map ----------------
        grid = obs.get("grid") or {}
        open_cells = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        allc = open_cells | burning
        safe_from = grid.get("safe_rows_from", 11)
        if safe_from is None:
            safe_from = 11
        flood = obs.get("flood") or {}
        wet = set()
        try:
            for c in (flood.get("wet") or []):
                wet.add(tuple(c))
        except Exception:
            wet = set()
        slow = float(flood.get("slow") or 1.0) if flood else 1.0
        wloss = float(flood.get("item_loss_per_tick") or 0.0) if flood else 0.0
        spread = float(flood.get("spread") or 0.0) if flood else 0.0
        passable = allc - burning
        walk = self.walk
        pick = self.pick_t
        drop = self.drop_t

        def wcost(c):
            return walk * slow if c in wet else walk

        # fire distance
        fd = {}
        frontier = list(burning)
        for c in burning:
            fd[c] = 0
        while frontier:
            nxt = []
            for c in frontier:
                for di, dj in N4:
                    n = (c[0] + di, c[1] + dj)
                    if n in allc and n not in wet and n not in fd:
                        fd[n] = fd[c] + 1
                        nxt.append(n)
            frontier = nxt

        # water distance
        wd = {}
        if wet:
            frontier = list(wet)
            for c in wet:
                wd[c] = 0
            while frontier:
                nxt = []
                for c in frontier:
                    for di, dj in N4:
                        n = (c[0] + di, c[1] + dj)
                        if n in passable and n not in wd:
                            wd[n] = wd[c] + 1
                            nxt.append(n)
                frontier = nxt
        ws = INF
        if spread > 0:
            ws = max(2.0, min(60.0, 0.9 / spread))

        # calibrate fire speed
        if self.prev is None:
            self.prev = (tick, fd, burning)
        else:
            pt, pfd, pburn = self.prev
            dt = tick - pt
            if dt >= 8:
                newly = [c for c in burning if c not in pburn]
                ds = sorted(pfd[c] for c in newly if c in pfd and pfd[c] >= 1)
                if ds:
                    q = ds[int(0.8 * (len(ds) - 1))]
                    ofs = dt / float(q)
                    self.fs = max(5.0, min(16.0, 0.6 * self.fs + 0.4 * ofs))
                self.prev = (tick, fd, burning)
        fs = self.fs

        # episode end
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_cap = tick + float(ticks_left)
        t_sh = INF
        old = None
        for t, s in self.hist:
            if t >= tick - 40:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 15 and share > old[1]:
            rate = (share - old[1]) / (tick - old[0])
            if rate > 0:
                t_sh = tick + (end_share - share) / (rate * 1.3)

        def ft(c):
            if c in burning:
                return tick
            d = fd.get(c)
            if d is None:
                return INF
            return tick + d * fs

        def ftp(c):
            if c in burning:
                return tick
            d = fd.get(c)
            if d is None:
                return INF
            return tick + d * fs * 0.8

        safe = [c for c in passable if c[1] >= safe_from]

        # latest time to be at a cell and still bank
        m = 4.0
        Lv = {}
        h = []
        for s in safe:
            v = min(ftp(s) - m, t_cap - drop - 2.0)
            Lv[s] = v
            h.append((-v, s))
        heapq.heapify(h)
        while h:
            nv, c = heapq.heappop(h)
            v = -nv
            if v < Lv.get(c, -INF):
                continue
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    cand = min(ftp(n) - m, v - wcost(n))
                    if cand > Lv.get(n, -INF):
                        Lv[n] = cand
                        heapq.heappush(h, (-cand, n))

        H, org = self._dij(safe, passable, wcost, track=True)

        # root position data
        if rc in Lv:
            Lroot = Lv[rc]
        else:
            Lroot = -INF
            for di, dj in N8:
                n = (rc[0] + di, rc[1] + dj)
                if n in Lv:
                    Lroot = max(Lroot, Lv[n] - walk)
        root_land = org.get(rc)
        if root_land is None:
            bh = INF
            for di, dj in N8:
                n = (rc[0] + di, rc[1] + dj)
                if n in H and H[n] < bh and n in org:
                    bh = H[n]
                    root_land = org[n]
        if root_land is None and safe:
            root_land = min(safe)

        # ---------------- candidates ----------------
        cands = []
        for it in floor:
            k = it.get("id")
            if self.fails.get(k, 0) >= 2:
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            c = tuple(it.get("cell") or (0, 0))
            R = []
            for di, dj in N8:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    R.append(n)
            if not R:
                continue
            value = float(it.get("value") or 0.0)
            start = float(it.get("start") or value)
            pos = c if c in passable else min(R, key=lambda r: (H.get(r, INF), r))
            ftr = max(ft(r) for r in R)
            if it.get("in_water"):
                tw = tick
            elif ws < INF and c in wd:
                tw = tick + wd[c] * ws
            else:
                tw = INF
            cands.append({
                "id": k, "cell": c, "pos": pos, "R": R, "ttg": float(ttg),
                "value": value, "start": start, "burning": bool(it.get("burning")),
                "ftc": ft(c), "ftr": ftr, "tw": tw,
            })
        if len(cands) > 8:
            cands.sort(key=lambda ck: -ck["value"] / (ck["ttg"] + 30.0))
            cands = cands[:8]
        n = len(cands)
        for ck in cands:
            ck["D"] = self._dij(ck["R"], passable, wcost)[0]
            ck["L"] = Lv.get(ck["pos"], -INF)

        iloss = self.iloss

        def val(ck, Tn):
            arr = Tn - pick
            margin = ck["ftr"] - arr
            if margin < -0.4 * fs:
                return None
            if margin >= fs:
                q = 1.0
            else:
                q = max(0.15, 0.45 + 0.55 * margin / fs)
            v = ck["value"]
            if ck["burning"]:
                v -= ck["start"] * iloss * (Tn - tick)
            elif Tn > ck["ftc"]:
                v -= ck["start"] * iloss * (Tn - ck["ftc"])
            if wloss > 0 and Tn > ck["tw"]:
                v -= ck["start"] * wloss * (Tn - ck["tw"])
            if v <= 0.05:
                return None
            return v * q

        def pfac(slack):
            if slack >= 1.5 * fs:
                return 1.0
            if slack >= 0:
                return 0.75 + 0.25 * slack / (1.5 * fs)
            return max(0.05, 0.75 * math.exp(slack / fs))

        def pend(Th):
            if t_sh >= INF:
                return 1.0
            s = t_sh - Th
            if s >= 25:
                return 1.0
            if s >= 0:
                return 0.6 + 0.4 * s / 25.0
            return max(0.0, 0.6 + 0.04 * s)

        def end_ok(Th):
            lim = t_cap - 1.0
            if wet:
                lim = t_cap - 3.0 - 0.06 * (Th - tick)
            return Th <= lim

        # lands
        lands = []
        land_idx = {}

        def lidx(cell):
            if cell not in land_idx:
                land_idx[cell] = len(lands)
                lands.append(cell)
            return land_idx[cell]

        root_li = lidx(root_land) if root_land is not None else None
        homeleg = []
        landi = []
        for ck in cands:
            hp = H.get(ck["pos"], INF)
            homeleg.append(hp + drop)
            lc = org.get(ck["pos"])
            landi.append(lidx(lc) if lc is not None else None)
        leg = [[INF] * n for _ in range(n)]
        for a in range(n):
            pa = cands[a]["pos"]
            for b in range(n):
                if a != b:
                    leg[a][b] = cands[b]["D"].get(pa, INF) + pick
        fromS = []
        for lc in lands:
            fromS.append([cands[b]["D"].get(lc, INF) + pick for b in range(n)])

        vals = [ck["value"] for ck in cands]
        nm = 1 << n
        rem = [0.0] * nm
        tot = sum(vals)
        rem[0] = tot
        for mask in range(1, nm):
            low = mask & (-mask)
            bi = low.bit_length() - 1
            rem[mask] = rem[mask ^ low] - vals[bi]

        CAPL = 3
        st = {}
        best = [-INF, None]

        def rec_best(score, first):
            if score > best[0]:
                best[0] = score
                best[1] = first

        def add(key, lab):
            lst = st.get(key)
            if lst is None:
                st[key] = [lab]
                return
            T, B, V = lab[0], lab[1], lab[2]
            for o in lst:
                if o[0] <= T + 1e-9 and o[1] >= B - 1e-9 and o[2] >= V - 1e-9:
                    return
            nl = [o for o in lst if not (T <= o[0] and B >= o[1] and V >= o[2])]
            nl.append(lab)
            if len(nl) > CAPL:
                nl.sort(key=lambda o: -(o[1] + o[2]) + 0.02 * o[0])
                nl = nl[:CAPL]
            st[key] = nl

        V0 = bag_value if bag else 0.0
        if not bag:
            rec_best(0.0, None)
        # root expansions
        if V0 > 0 and home_ticks is not None and root_li is not None:
            Th = tick + float(home_ticks)
            if end_ok(Th):
                p = pfac(Lroot - tick) * pend(Th)
                B2 = V0 * p
                rec_best(B2 - 1e-4 * Th, ("home",))
                add((0, "S", root_li), (Th, B2, 0.0, ("home",)))
        for b in range(n):
            ck = cands[b]
            Tn = tick + ck["ttg"]
            if Tn > t_cap:
                continue
            v = val(ck, Tn)
            if v is None:
                continue
            if Tn > ck["L"] + fs:
                continue
            add((1 << b, "I", b), (Tn, 0.0, V0 + v, ("get", ck["id"])))

        order = sorted(range(nm), key=lambda x: bin(x).count("1"))
        nl_ = len(lands)
        for mask in order:
            # item states
            for a in range(n):
                if not (mask >> a) & 1:
                    continue
                lst = st.get((mask, "I", a))
                if not lst:
                    continue
                ca = cands[a]
                for (T, B, V, first) in lst:
                    if B + V + rem[mask] <= best[0]:
                        continue
                    hl = homeleg[a]
                    if hl < INF and landi[a] is not None:
                        Th = T + hl
                        if end_ok(Th):
                            p = pfac(ca["L"] - T) * pend(Th)
                            B2 = B + V * p
                            rec_best(B2 - 1e-4 * Th, first)
                            add((mask, "S", landi[a]), (Th, B2, 0.0, first))
                    la = leg[a]
                    for b in range(n):
                        if (mask >> b) & 1:
                            continue
                        Tn = T + la[b]
                        if Tn > t_cap:
                            continue
                        cb = cands[b]
                        v = val(cb, Tn)
                        if v is None or Tn > cb["L"] + fs:
                            continue
                        add((mask | (1 << b), "I", b), (Tn, B, V + v, first))
            # safe states
            for li in range(nl_):
                lst = st.get((mask, "S", li))
                if not lst:
                    continue
                fl = fromS[li]
                for (T, B, V, first) in lst:
                    if B + rem[mask] <= best[0]:
                        continue
                    for b in range(n):
                        if (mask >> b) & 1:
                            continue
                        Tn = T + fl[b]
                        if Tn > t_cap:
                            continue
                        cb = cands[b]
                        v = val(cb, Tn)
                        if v is None or Tn > cb["L"] + fs:
                            continue
                        add((mask | (1 << b), "I", b), (Tn, B, v, first))

        if best[1] is not None:
            return best[1]

        # ---------------- no good plan ----------------
        if bag:
            if home_ticks is not None:
                return ("home",)
            return ("home", True)

        # empty bag: nothing can be lost by trying
        bestk, bests = None, None
        for ck in cands:
            s = ck["value"] / (ck["ttg"] + 20.0)
            if bests is None or s > bests:
                bestk, bests = ck["id"], s
        if bestk is not None:
            return ("get", bestk)

        # through fire
        dist = {rc: 0.0}
        hq = [(0.0, rc)]
        while hq:
            d, c = heapq.heappop(hq)
            if d > dist.get(c, INF):
                continue
            for di, dj in N4:
                nn = (c[0] + di, c[1] + dj)
                if nn in allc:
                    nd = d + walk + (1000.0 if nn in burning else 0.0)
                    if nd < dist.get(nn, INF):
                        dist[nn] = nd
                        heapq.heappush(hq, (nd, nn))
        per_cell = walk * self.hloss
        bestk, bestv = None, 0.0
        for it in floor:
            k = it.get("id")
            if k in self.skip_fire:
                continue
            v = float(it.get("value") or 0.0)
            if it.get("burning"):
                v *= 0.6
            if v < 0.3:
                continue
            c = tuple(it.get("cell") or (0, 0))
            dmin = INF
            for di, dj in N8:
                nn = (c[0] + di, c[1] + dj)
                if nn in dist:
                    dmin = min(dmin, dist[nn])
            if dmin >= INF:
                continue
            nb = int(dmin // 1000.0)
            need = nb * per_cell
            if health > 2.2 * need + 10:
                chance = 1.0
            elif health > need + 4:
                chance = 0.35
            else:
                continue
            sc = v * chance
            if sc > bestv:
                bestk, bestv = k, sc
        if bestk is not None:
            return ("get", bestk, True)
        return None
```