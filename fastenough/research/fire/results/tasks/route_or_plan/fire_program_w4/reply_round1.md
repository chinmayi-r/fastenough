The recorded games show four patterns, and the new program changes each one:

- **Order of pickup.** The planner first fetches items that the fire will soon threaten, usually beyond the partition. It then sweeps back toward home and leaves safe items near the strip for last. The old program went for items next to the fire (its "urgency" bonus, as with room 100 item 7) and got trapped. It also took the nearest valuable item first (rooms 101, 102, 105, 106).
- **Banking.** The planner almost never banks mid-run; it fills one bag and banks once. The old program walked home with small bags (rooms 102, 105, 107, 108) and lost the time.
- **Plan search.** The new program estimates when fire reaches each cell: distance from the fire times a spread speed measured from the fastest observed finger of the fire. From that it computes, for every cell, the latest time it can leave and still reach the strip.
- **Scoring a plan.** A small search over subsets and orders of items (a DP) scores each plan. The score is the expected bag value, discounted by how close each pick and the walk home come to the fire and to the episode end. The program fetches the first item of the best plan. It goes home only when "bank now", or "bank now, then plan again from the strip", scores higher.
- **When trapped or the rest is cut off.** It compares "home through fire" with fetching an item first, through fire if needed, then going home. Each option is weighted by the value at stake and a survival chance that depends on health and on the fire cells to cross. With an empty bag, it crosses fire only when survival is likely and the item is worth it.

```python
import math
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
TP = 12.0   # slack scale for reaching an item before fire
TH = 10.0   # slack scale for the way home
TE = 15.0   # slack scale for the episode end


def sig(x):
    if x > 30:
        return 1.0
    if x < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def bfs(sources, allowed):
    dist = {}
    dq = deque()
    for c in sources:
        if c in allowed and c not in dist:
            dist[c] = 0
            dq.append(c)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        for di, dj in NB4:
            n = (c[0] + di, c[1] + dj)
            if n in allowed and n not in dist:
                dist[n] = d
                dq.append(n)
    return dist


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
        self.src_tick = None
        self.dsrc = None
        self.maxd = 0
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
    def _reach(self, c, allowed):
        out = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                n = (c[0] + di, c[1] + dj)
                if n in allowed:
                    out.append(n)
        return out

    def _fire_dij(self, sources, open_all, burning):
        dist = {}
        h = []
        for c in sources:
            if c not in open_all:
                continue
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
                if n in open_all:
                    nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                    if n not in dist or nc < dist[n]:
                        dist[n] = nc
                        heapq.heappush(h, (nc, n))
        return dist

    def _psurv(self, fires, tn, health, fs):
        grow = 0.4 * tn / max(fs, 1.0)
        extra = grow if fires > 0 else 0.3 * grow
        cost = (fires + extra) * self.walk * self.hloss
        return sig((health - cost - 12.0) / 8.0)

    # ------------------------------------------------------------------
    def _decide(self, obs):
        now = int(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        self.hist.append((now, share))
        end_share = float(obs.get("end_share") or self.end_share)
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = list(obs.get("bag") or [])
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        health = float(obs.get("health", 100) or 0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
        home = obs.get("home") or {}
        ht = home.get("ticks")

        if last is not None and result is not None and not result.get("done", True):
            kind = last[0]
            if kind == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif kind == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                self.skip_free.add(last[1])

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - now
        cap = now + float(ticks_left) - 1.0

        # episode end by burning share
        T_end = cap + 1.0
        rate = 0.0
        if now >= 30 and share > 0:
            rate = share / float(now)
        for t, s in self.hist:
            if t >= now - 60:
                if now - t >= 30 and share > s:
                    rate = max(rate, (share - s) / float(now - t))
                break
        if rate > 0:
            T_end = min(T_end, now + (end_share - share) / (rate * 1.15))

        # ---------------- maps ----------------
        grid = obs.get("grid") or {}
        open_all = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_all |= burning
        open_all.add(rc)
        passable = open_all - burning
        safe_from = grid.get("safe_rows_from", 11)
        safe_all = [c for c in open_all if c[1] >= safe_from]
        safe_free = [c for c in safe_all if c not in burning]

        # fire speed (ticks per cell of the fastest finger)
        if self.src_tick is None and burning:
            self.src_tick = now
            self.dsrc = bfs(list(burning), open_all)
        if self.dsrc is not None:
            for c in burning:
                d = self.dsrc.get(c)
                if d is not None and d > self.maxd:
                    self.maxd = d
        fs = 12.0
        if self.src_tick is not None and self.maxd >= 1:
            el = now - self.src_tick
            if el >= 10:
                est = el / float(self.maxd)
                w = min(1.0, self.maxd / 4.0)
                fs = (1.0 - w) * 12.0 + w * est
        fs = max(6.0, min(30.0, fs))

        fd = bfs(list(burning), open_all)
        A = {}
        for c in open_all:
            if c in burning:
                A[c] = now - 1.0
            else:
                d = fd.get(c)
                A[c] = now + 999.0 if d is None else now + d * fs

        dhome = bfs(safe_free, passable)

        L = {}
        heap = []
        for c in safe_free:
            v = A[c] - self.drop_t
            if v > L.get(c, -1e9):
                L[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if L.get(c) != v:
                continue
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in passable:
                    cand = min(A[n], v - self.walk)
                    if cand > L.get(n, -1e9):
                        L[n] = cand
                        heapq.heappush(heap, (-cand, n))

        # ---------------- protect the bag ----------------
        if bag:
            if robot.get("in_fire") or health < 30:
                return ("home",) if ht is not None else ("home", True)
            if ht is None:
                return self._trapped(rc, floor, bag, bag_value, health, now, cap, T_end, fs,
                                     open_all, burning, safe_all)

        # ---------------- candidates ----------------
        C = []
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            R = self._reach(c, passable)
            if not R:
                continue
            dhs = [dhome[x] for x in R if x in dhome]
            if not dhs:
                continue
            C.append({
                "id": k, "c": c, "R": R,
                "A_r": max(A[x] for x in R),
                "L_r": max(L.get(x, -1e9) for x in R),
                "home_t": min(dhs) * self.walk + self.drop_t,
                "v": float(it.get("value") or 0.0),
                "start": float(it.get("start") or it.get("value") or 0.0),
                "burning": bool(it.get("burning")),
                "A_c": A.get(c, now + 999.0),
                "g0": float(tg),
            })
        C.sort(key=lambda x: -x["v"])
        C = C[:9]
        n = len(C)

        D = [[None] * n for _ in range(n)]
        for i in range(n):
            ci = C[i]
            src = [ci["c"]] if ci["c"] in passable else ci["R"]
            dist = bfs(src, passable)
            for k in range(n):
                if k == i:
                    continue
                ds = [dist[x] for x in C[k]["R"] if x in dist]
                if ds:
                    D[i][k] = min(ds) * self.walk + self.pick_t

        P0 = sig((L.get(rc, now - 20.0) - now) / TH) if rc in passable else 0.2

        E0 = 0.0
        if bag and ht is not None:
            th = now + float(ht)
            E0 = bag_value * min(P0, sig((T_end - th) / TE))

        g0A = [c["g0"] for c in C]
        EA, firstA, _ = self._dp(C, D, g0A, now, P0, bag_value, cap, T_end, E0, now)

        if bag:
            EB = E0
            if n > 0 and ht is not None:
                dr = bfs([rc], passable)
                ss = [s for s in safe_free if s in dr]
                if ss:
                    sstar = min(ss, key=lambda s: (dr[s], s))
                    ds = bfs([sstar], passable)
                    g0B = []
                    for c in C:
                        dd = [ds[x] for x in c["R"] if x in ds]
                        g0B.append(min(dd) * self.walk + self.pick_t if dd else None)
                    EBi, _, _ = self._dp(C, D, g0B, now + float(ht), 1.0, 0.0, cap, T_end, 0.0, now)
                    EB = E0 + 0.97 * EBi
            if firstA is not None and EA >= EB - 1e-9 and EA > E0 + 1e-9:
                return ("get", C[firstA]["id"])
            return ("home",)

        if firstA is not None and EA > 0.02:
            return ("get", C[firstA]["id"])

        if health < 35:
            return None
        return self._trapped(rc, floor, bag, bag_value, health, now, cap, T_end, fs,
                             open_all, burning, safe_all)

    # ------------------------------------------------------------------
    def _dp(self, C, D, g0, t0, P0, bag, cap, T_end, E_init, now):
        n = len(C)
        pick = self.pick_t
        iloss = self.iloss
        bestE, bestFirst, bestT = E_init, None, None
        if n == 0:
            return bestE, bestFirst, bestT

        def vat(c, t):
            v = c["v"]
            if c["burning"]:
                v -= c["start"] * iloss * max(0.0, t - pick - now)
            elif t - pick > c["A_c"]:
                v -= c["start"] * iloss * (t - pick - c["A_c"])
            return v

        def ext(j, t, S, P):
            c = C[j]
            if t + c["home_t"] > cap:
                return None
            v = vat(c, t)
            if v <= 0.02:
                return None
            pj = sig((c["A_r"] - (t - pick)) / TP)
            hs = c["L_r"] - t
            if hs < -30:
                return None
            return (t, S + v * pj, min(P, sig(hs / TH)))

        states = {}

        def put(key, e):
            lst = states.get(key)
            if lst is None:
                states[key] = [e]
                return
            lst.append(e)
            bp = max(lst, key=lambda x: ((bag + x[1]) * x[2], -x[0]))
            bt = min(lst, key=lambda x: (x[0], -(bag + x[1]) * x[2]))
            if bp is bt or bt[0] >= bp[0]:
                states[key] = [bp]
            else:
                states[key] = [bp, bt]

        for j in range(n):
            if g0[j] is None:
                continue
            e = ext(j, t0 + g0[j], 0.0, P0)
            if e is not None:
                put((1 << j, j), (e[0], e[1], e[2], j))

        for mask in range(1, 1 << n):
            for lastj in range(n):
                if not (mask >> lastj) & 1:
                    continue
                lst = states.get((mask, lastj))
                if not lst:
                    continue
                cj = C[lastj]
                Drow = D[lastj]
                for (t, S, P, first) in lst:
                    th = t + cj["home_t"]
                    if th <= cap:
                        Pf = min(P, sig((T_end - th) / TE))
                        E = (bag + S) * Pf
                        if E > bestE + 1e-9 or (bestFirst is not None and abs(E - bestE) <= 1e-9
                                                 and bestT is not None and th < bestT):
                            bestE, bestFirst, bestT = E, first, th
                    for k in range(n):
                        if (mask >> k) & 1:
                            continue
                        d = Drow[k]
                        if d is None:
                            continue
                        ne = ext(k, t + d, S, P)
                        if ne is None:
                            continue
                        put((mask | (1 << k), k), (ne[0], ne[1], ne[2], first))
        return bestE, bestFirst, bestT

    # ------------------------------------------------------------------
    def _trapped(self, rc, floor, bag, bag_value, health, now, cap, T_end, fs,
                 open_all, burning, safe_all):
        from_r = self._fire_dij([rc], open_all, burning)
        to_safe = self._fire_dij(safe_all, open_all, burning)
        best, bestE = None, -1.0
        if bag:
            h = to_safe.get(rc)
            if h is None:
                return ("home", True)
            tn = h[1] * self.walk + self.drop_t
            p = self._psurv(h[0], tn, health, fs) * sig((T_end - now - tn) / TE)
            bestE, best = bag_value * p, ("home", True)
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            c = tuple(it["cell"])
            R = self._reach(c, open_all)
            gos = [from_r[x] for x in R if x in from_r]
            backs = [to_safe[x] for x in R if x in to_safe]
            if not gos or not backs:
                continue
            go, back = min(gos), min(backs)
            fires = go[0] + back[0]
            steps = go[1] + back[1]
            tn = steps * self.walk + self.pick_t + self.drop_t
            if now + tn > cap:
                continue
            v = float(it.get("value") or 0.0)
            if it.get("burning"):
                v -= float(it.get("start") or v) * self.iloss * (go[1] * self.walk + self.pick_t)
            if v <= 0.05:
                continue
            p = self._psurv(fires, tn, health, fs) * sig((T_end - now - tn) / TE)
            if not bag and p < 0.5:
                continue
            E = (bag_value + v) * p
            free = go[0] == 0 and it.get("ticks_to_get") is not None and k not in self.skip_free
            cmd = ("get", k) if free else ("get", k, True)
            if E > bestE + 1e-9:
                bestE, best = E, cmd
        if not bag:
            if best is None or bestE < 0.4:
                return None
        if best is None:
            return ("home", True) if bag else None
        return best
```