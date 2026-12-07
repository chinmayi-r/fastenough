The recorded games show these problems with the previous program:
- **It took the nearest valuable item first.** For example item 0 in room 105, item 3 in room 102 and item 4 in room 106 sit next to the safe strip, while the planner first went for items the fire would soon cut off.
- **It banked after one or two items** (rooms 105, 107 and 108), which wasted many ticks walking. The planner carried almost everything in one trip and banked once at the end.
- **Its fire-urgency term drew it towards items next to the fire.** Item 7 in room 100 is an example: the robot got cut off from home.
- **When trapped with a small bag it walked home through fire.** The planner instead crossed the fire to a valuable item and then went home.

What the new program does:
- **Plans a whole trip.** It searches over subsets of items and keeps, for each, the fastest order to collect them and walk home.
- **Checks each step against the fire.** Each pick must happen before the fire is predicted to reach that spot. After each pick there must still be time to get home before the fire closes the route; the safety margin grows with the value carried.
- **Learns how fast the fire moves.** It measures how far the fire front has spread since the start of the episode.
- **Takes the biggest-value plan, then the shortest.** Near-home items naturally come last.
- **Uses fire routes only when trapped.** With no fire-free option, it walks through fire to an item or home if its health allows.

```python
import heapq
from collections import deque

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
        self.total = float(rules.get("total_value", 0) or 0)
        self.skip_free = set()
        self.skip_fire = set()
        self.hist = []
        self.b0 = None
        self.t0 = 0
        self.fails = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        self.hist.append((tick, share))
        end_share = obs.get("end_share", self.end_share) or self.end_share
        walk, pick_t, drop_t = self.walk, self.pick_t, self.drop_t

        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        health = float(obs.get("health", 100) or 0)

        last, result = obs.get("last_command"), obs.get("last_result")
        trapped_flag = False
        if last is not None and result is not None and not result.get("done", True):
            self.fails += 1
            if last[0] == "home":
                if len(last) > 1 and last[1] is True:
                    return None
                trapped_flag = True
            elif last[0] == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip_free.add(last[1])
        else:
            self.fails = 0
        if self.fails > 6:
            return None

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

        total = float(obs.get("total_value") or self.total or 1.0) or 1.0

        # ---------------- maps ----------------
        grid = obs["grid"]
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_cells |= burning
        passable = open_cells - burning
        safe_from = grid.get("safe_rows_from", 11)
        safe = [c for c in open_cells if c[1] >= safe_from]

        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def fdist(c):
            return fd.get(c, 99)

        # fire speed estimate (ticks per cell of the fastest front)
        if not self.b0 and burning:
            self.b0 = set(burning)
            self.t0 = tick
        fs = 12.0
        if self.b0:
            d0 = {}
            dq = deque()
            for c in self.b0:
                if c in open_cells:
                    d0[c] = 0
                    dq.append(c)
            while dq:
                c = dq.popleft()
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells and n not in d0:
                        d0[n] = d0[c] + 1
                        dq.append(n)
            D = 0
            for c in burning:
                if c in d0 and d0[c] > D:
                    D = d0[c]
            fs = (tick - self.t0 + 12.0 * 4) / (D + 4.0)
            fs = max(7.0, min(20.0, fs))

        # ticks until the episode ends
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = float(ticks_left)
        old = None
        for t, s in self.hist:
            if t >= tick - 50:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate)

        dhome = {}
        dq = deque()
        for c in safe:
            if c in passable:
                dhome[c] = 0
                dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in passable and n not in dhome:
                    dhome[n] = dhome[c] + 1
                    dq.append(n)

        S = {}
        heap = []
        for c in safe:
            if c in passable:
                v = fdist(c)
                S[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if S.get(c, -1) > v:
                continue
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    cand = min(v, fdist(n))
                    if cand > S.get(n, -1):
                        S[n] = cand
                        heapq.heappush(heap, (-cand, n))

        def reach(c):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        out.append(n)
            return out

        rc = tuple(obs["robot"]["cell"])
        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---------------- plan a fire-free trip ----------------
        cands = []
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            P = [n for n in reach(c) if n in passable]
            if not P:
                continue
            hd = [dhome[n] for n in P if n in dhome]
            if not hd:
                continue
            v = float(it.get("value") or 0.0)
            st = float(it.get("start") or v)
            cands.append({
                "id": k, "c": c, "P": P, "tg": float(tg),
                "h": min(hd) * walk + drop_t,
                "s": max(S.get(n, 0) for n in P) * fs,
                "tf": max(fdist(n) for n in P) * fs,
                "tcell": fdist(c) * fs,
                "v": v, "st": st, "burn": bool(it.get("burning")),
            })
        cands.sort(key=lambda d: -d["v"])
        cands = cands[:10]
        N = len(cands)

        def valat(cd, t_arr):
            if cd["burn"]:
                lost = cd["st"] * self.iloss * max(0.0, t_arr)
            else:
                lost = cd["st"] * self.iloss * max(0.0, t_arr - cd["tcell"])
            return max(0.0, cd["v"] - lost)

        def feas(cd, t_done, carry):
            t_arr = t_done - pick_t
            if t_arr > cd["tf"] - 6.0:
                return False
            m_home = 8.0 + 30.0 * carry / total
            if t_done + cd["h"] + m_home > cd["s"]:
                return False
            if t_done + cd["h"] + 10.0 > t_end:
                return False
            return True

        Dm = [[None] * N for _ in range(N)]
        for i in range(N):
            ci = cands[i]["c"]
            dist = {ci: 0}
            dq = deque([ci])
            while dq:
                c = dq.popleft()
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in passable and n not in dist:
                        dist[n] = dist[c] + 1
                        dq.append(n)
            for j in range(N):
                if i == j:
                    continue
                ds = [dist[p] for p in cands[j]["P"] if p in dist]
                if ds:
                    Dm[i][j] = min(ds) * walk + pick_t

        plan_first = None
        if N > 0:
            best = [dict() for _ in range(1 << N)]
            for i, cd in enumerate(cands):
                t = cd["tg"]
                va = valat(cd, t - pick_t)
                if va <= 0.05:
                    continue
                if feas(cd, t, bag_value + va):
                    best[1 << i][i] = (t, va, -1)
            top_score, top_state = (0.0 if bag else None), None
            for mask in range(1, 1 << N):
                bm = best[mask]
                if not bm:
                    continue
                for i, (t, va, par) in list(bm.items()):
                    sc = va - 0.002 * (t + cands[i]["h"])
                    if top_score is None or sc > top_score:
                        top_score, top_state = sc, (mask, i)
                    for j in range(N):
                        if (mask >> j) & 1:
                            continue
                        dij = Dm[i][j]
                        if dij is None:
                            continue
                        t2 = t + dij
                        vj = valat(cands[j], t2 - pick_t)
                        if vj <= 0.05:
                            continue
                        v2 = va + vj
                        if not feas(cands[j], t2, bag_value + v2):
                            continue
                        m2 = mask | (1 << j)
                        o = best[m2].get(j)
                        if o is None or t2 < o[0]:
                            best[m2][j] = (t2, v2, i)
            if top_state is not None:
                mask, lst = top_state
                guard = 0
                while guard < 20:
                    guard += 1
                    par = best[mask][lst][2]
                    if par == -1:
                        break
                    mask = mask ^ (1 << lst)
                    lst = par
                plan_first = cands[lst]["id"]

        if plan_first is not None:
            return ("get", plan_first)

        if bag and ht is not None and not trapped_flag:
            return ("home",)

        # ---------------- fire routes ----------------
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
                    if n in open_cells:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        from_robot = fire_dij([rc])
        to_safe = fire_dij(safe)
        cell_dmg = self.hloss * walk

        def item_trip(it):
            c = tuple(it["cell"])
            bestp = None
            for p in reach(c):
                if p not in from_robot or p not in to_safe:
                    continue
                g, b = from_robot[p], to_safe[p]
                f = g[0] + b[0] + (pick_t / walk if p in burning else 0.0)
                s = g[1] + b[1]
                key = (f, s)
                if bestp is None or key < bestp:
                    bestp = key
            return bestp

        if bag:
            # trapped with a load: home through fire, or an item on the way
            options = []
            if rc in to_safe:
                f, s = to_safe[rc]
                dmg = cell_dmg * (f + 0.2 * s) + 4.0
                options.append((bag_value, -dmg, ("home", True), dmg))
            for it in floor:
                k = it["id"]
                if k in self.skip_fire:
                    continue
                tr = item_trip(it)
                if tr is None:
                    continue
                f, s = tr
                dmg = cell_dmg * (f + 0.2 * s) + 6.0
                t_need = s * walk + pick_t + drop_t
                if t_need + 10 > t_end:
                    continue
                v = float(it.get("value") or 0.0)
                if v < 0.5:
                    continue
                options.append((bag_value + v, -dmg, ("get", k, True), dmg))
            ok = [o for o in options if health - o[3] >= 12.0]
            if ok:
                ok.sort(key=lambda o: (o[0], o[1]), reverse=True)
                return ok[0][2]
            return ("home", True)

        # empty bag: fetch something through fire if health allows
        if health < 30:
            return None
        best_k, best_sc = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            tr = item_trip(it)
            if tr is None:
                continue
            f, s = tr
            dmg = cell_dmg * (f + 0.2 * s) + 6.0
            if health - dmg < 10:
                continue
            t_need = s * walk + pick_t + drop_t
            if t_need + 15 > t_end:
                continue
            v = float(it.get("value") or 0.0)
            st = float(it.get("start") or v)
            if it.get("burning"):
                v -= st * self.iloss * s * walk * 0.5
            if v < 0.5:
                continue
            sc = v / (t_need + 30.0 + 0.3 * dmg)
            if best_sc is None or sc > best_sc:
                best_k, best_sc = k, sc
        if best_k is not None:
            return ("get", best_k, True)
        return None
```