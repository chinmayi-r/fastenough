The recorded games show four things:
- **One trip home.** The planner loads the bag with almost everything and banks once at the end. The previous program banked early ("home" after 1–3 items), and each extra round trip cost 40–90 ticks while items burned.
- **Far items first.** The planner starts with items deep in the far half or near the fire, because they will be cut off soon. It leaves items close to the safe strip for last. The previous program took the nearest high-value item first (rooms 100, 102, 105, 106, 109), and the far ones burned.
- **Risky crossings with an empty bag are free.** Dying with an empty bag loses nothing already banked. Dying with a full bag loses everything in it.

What this program does differently:
- **Plans a whole tour each decision.** It searches over orders of the remaining items, with "bank" as a possible step, and plays only the first command before planning again.
- **Predicts when each cell will burn.** It takes the distance from the fire and multiplies by a fire speed it re-estimates from the cells that newly caught fire.
- **Checks the way home.** From those burn times it computes, for every cell, the latest time the robot can stand there and still get home and bank. This includes the estimated end of the episode, which comes from how fast the burning share is growing.
- **Handles the burst.** Once the pipe bursts, wet cells count as slow to walk and never burn. Items in water lose value over time in the plan.
- **Risks fire only with an empty bag.** It walks through fire only when the bag is empty and no fire-free plan is left. It walks home through fire only if the fire-free way home is gone.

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
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.fs = 9.0
        self.prev = None
        self.hist = []
        self.skip_free = set()
        self.skip_fire = set()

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
    def _rev_dij(self, sources, passable, wcost):
        dist = {}
        h = []
        for s in sources:
            if s in passable:
                dist[s] = 0.0
                h.append((0.0, s))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    nd = d + wcost(n)
                    if nd < dist.get(n, INF):
                        dist[n] = nd
                        heapq.heappush(h, (nd, n))
        return dist

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = float(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share", self.end_share) or self.end_share)
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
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
                 and (it.get("value") or 0) > 0.02
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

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
        passable = allc - burning
        walk = self.walk

        def wcost(c):
            return walk * slow if c in wet else walk

        # fire distance (BFS over open, non-wet cells)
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
                    self.fs = max(4.0, min(16.0, 0.6 * self.fs + 0.4 * ofs))
                self.prev = (tick, fd, burning)
        fs = self.fs

        # episode end estimate
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = tick + float(ticks_left)
        old = None
        for t, s in self.hist:
            if t >= tick - 40:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 15 and share > old[1]:
            rate = (share - old[1]) / (tick - old[0])
            if rate > 0:
                t_end = min(t_end, tick + (end_share - share) / (rate * 1.4))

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
            v = min(ftp(s) - m, t_end - self.drop_t - 2.0)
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

        H = self._rev_dij(safe, passable, wcost)

        # ---------------- urgent bag protection ----------------
        if bag:
            if home_ticks is None:
                return ("home", True)
            if robot.get("in_fire"):
                return ("home",)

        # ---------------- candidates ----------------
        cands = []
        for it in floor:
            k = it.get("id")
            if k in self.skip_free:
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
            D = self._rev_dij(R, passable, wcost)
            dsafe = min([D.get(s, INF) for s in safe] or [INF])
            pos = c if c in passable else min(R)
            value = float(it.get("value") or 0.0)
            start = float(it.get("start") or value)
            cands.append({
                "id": k, "cell": c, "pos": pos, "D": D, "dsafe": dsafe,
                "ttg": float(ttg), "value": value, "start": start,
                "burning": bool(it.get("burning")), "water": bool(it.get("in_water")),
                "ft": ft(c),
            })

        iloss = self.iloss
        pick = self.pick_t
        drop = self.drop_t

        def val(ck, Tn):
            v = ck["value"]
            if ck["burning"]:
                v -= ck["start"] * iloss * (Tn - tick)
            else:
                f = ck["ft"]
                if Tn - pick > f + 0.5 * fs:
                    return None
                if Tn > f:
                    v -= ck["start"] * iloss * (Tn - f)
            if ck["water"] and wloss > 0:
                v -= ck["start"] * wloss * (Tn - tick)
            if v <= 0.05:
                return None
            return v

        def pfac(slack):
            if slack >= 1.5 * fs:
                return 1.0
            if slack >= 0:
                return 0.75 + 0.25 * slack / (1.5 * fs)
            return max(0.05, 0.75 * math.exp(slack / fs))

        best = [0.0, None]
        nodes = [0]
        CAP = 12000
        ncand = len(cands)

        def rec(pos, T, bagv, banked, mask, first, root):
            nodes[0] += 1
            score = banked - 1e-4 * (T - tick)
            if first is not None and score > best[0]:
                best[0] = score
                best[1] = first
            if nodes[0] > CAP:
                return
            ub = banked + bagv
            for k in range(ncand):
                if not (mask >> k) & 1:
                    ub += cands[k]["value"]
            if ub <= best[0]:
                return
            children = []
            if bagv > 0 and pos != "S":
                if root:
                    Th = tick + float(home_ticks)
                    slack = Lv.get(rc, -INF) - tick
                else:
                    Th = T + H.get(pos, INF) + drop
                    slack = Lv.get(pos, -INF) - T
                if Th < INF and Th <= t_end + 5:
                    children.append((Th, "S", 0.0, banked + bagv * pfac(slack), mask,
                                     first if first is not None else ("home",)))
            for k in range(ncand):
                if (mask >> k) & 1:
                    continue
                ck = cands[k]
                if root:
                    Tn = tick + ck["ttg"]
                elif pos == "S":
                    Tn = T + ck["dsafe"] + pick
                else:
                    Tn = T + ck["D"].get(pos, INF) + pick
                if Tn >= INF or Tn > t_end:
                    continue
                v = val(ck, Tn)
                if v is None:
                    continue
                if Tn > Lv.get(ck["pos"], -INF) + fs:
                    continue
                children.append((Tn, ck["pos"], bagv + v, banked, mask | (1 << k),
                                 first if first is not None else ("get", ck["id"])))
            children.sort(key=lambda x: x[0])
            for ch in children:
                rec(ch[1], ch[0], ch[2], ch[3], ch[4], ch[5], False)

        rec(rc, tick, bag_value if bag else 0.0, 0.0, 0, None, True)

        if best[1] is not None:
            return best[1]

        # ---------------- no good plan ----------------
        if bag:
            if home_ticks is not None:
                return ("home",)
            return ("home", True)

        # empty bag: nothing to lose
        bestk, bests = None, None
        for ck in cands:
            s = ck["value"] / (ck["ttg"] + 20.0)
            if bests is None or s > bests:
                bestk, bests = ck["id"], s
        if bestk is not None:
            return ("get", bestk)

        bestk, bestv = None, None
        for it in floor:
            k = it.get("id")
            if k in self.skip_fire:
                continue
            v = float(it.get("value") or 0.0)
            if it.get("burning"):
                v *= 0.7
            if v < 0.3:
                continue
            if bestv is None or v > bestv:
                bestk, bestv = k, v
        if bestk is not None and (obs.get("health", 0) or 0) > 10:
            return ("get", bestk, True)
        return None
```