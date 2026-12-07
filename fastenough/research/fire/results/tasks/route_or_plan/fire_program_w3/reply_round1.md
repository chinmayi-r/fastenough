The recorded games point to three problems with the previous program, and this version changes four things:

- **It banked too often.** It went home after one or two items (rooms 105, 106, 107, 108). The planner instead fills the bag over one long trip and usually banks once.
- **It took the near, safe items first.** The planner goes beyond the partition first, for items the fire will soon cut off (101: item 7; 102: items 0, 5, 6; 105: item 2). It leaves the items near the safe strip for later.
- **It feared fire too much.** Crossing one burning cell costs about 8 health, which is cheap when the bag is worth a lot (room 100, decision 2).
- **New planning rule.** Each decision searches short sequences of fire-free picks, each ending with a trip home. The score is the bag times the chance of getting home, plus a discounted credit for items still reachable on a later trip.
- **Fire speed is measured.** The program learns how fast the fire advances from when cells start burning. It uses a soft (logistic) margin instead of hard cut-offs, so it keeps collecting while the route home is clear by a fair margin.
- **When trapped with a bag,** it compares going home through fire with picking one more item first, by expected value. With an empty bag and nothing reachable fire-free, it only goes through fire when the health cost leaves a good chance of survival.
- **It guards against repeated failures,** and every branch returns a legal command or None.

```python
import math
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def logi(x):
    if x >= 30.0:
        return 1.0
    if x <= -30.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def bfs(sources, allowed):
    dist = {}
    dq = deque()
    for c in sources:
        if c not in dist:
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
        self.hist = []
        self.skip_free = set()
        self.skip_fire = set()
        self.d0 = None
        self.t0 = 0
        self.seen = set()
        self.ratios = []
        self.prev_tick = None
        self.fail_streak = 0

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
    def _learn_fire(self, tick, burning, fire_cells):
        if self.d0 is None:
            if burning:
                self.d0 = bfs(burning, fire_cells)
                self.t0 = tick
                self.seen = set(burning)
        else:
            new = burning - self.seen
            if new:
                lo = self.prev_tick if self.prev_tick is not None else tick
                mid = 0.5 * (lo + tick) - self.t0
                for c in new:
                    d = self.d0.get(c)
                    if d and d > 0 and mid > 0:
                        self.ratios.append(mid / float(d))
                self.seen |= new
        self.prev_tick = tick
        base = 9.0
        r = sorted(self.ratios)
        if len(r) >= 3:
            p = r[len(r) // 4]
            w = min(len(r), 12) / 12.0
            base = (1.0 - w) * base + w * p
        return max(5.0, min(base, 25.0))

    # ------------------------------------------------------------------
    def _fire_dij(self, sources, stand, burning):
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
                if n in stand:
                    nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                    if n not in dist or nc < dist[n]:
                        dist[n] = nc
                        heapq.heappush(h, (nc, n))
        return dist

    def _fire_branch(self, has_bag, bag_value, health, rc, stand, burning,
                     safe_all, floor, t_end):
        walk, pick, drop = self.walk, self.pick_t, self.drop_t
        from_r = self._fire_dij([rc], stand, burning)
        to_s = self._fire_dij(safe_all, stand, burning)

        def ps(fires):
            cost = fires * walk * self.hloss * 1.6 + 6.0
            return logi((health - cost - 6.0) / 8.0)

        opts = []
        if has_bag:
            f = to_s.get(rc)
            if f is not None:
                tn = f[1] * walk + drop
                opts.append((max(bag_value, 0.01) * ps(f[0]) * logi((t_end - tn) / 10.0),
                             ("home", True)))
        for it in floor:
            k = it["id"]
            c = tuple(it["cell"])
            rk = [(c[0] + di, c[1] + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                  if (c[0] + di, c[1] + dj) in stand]
            gs = [from_r[x] for x in rk if x in from_r]
            bs = [to_s[x] for x in rk if x in to_s]
            if not gs or not bs:
                continue
            g = min(gs)
            b = min(bs)
            free_ok = (it.get("ticks_to_get") is not None and k not in self.skip_free
                       and g[0] == 0)
            if not free_ok and k in self.skip_fire:
                continue
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            tn = steps * walk + pick + drop
            v = float(it.get("value") or 0.0)
            st = float(it.get("start") or v)
            if it.get("burning"):
                v -= st * self.iloss * (g[1] * walk)
            if v <= 0.05:
                continue
            sc = (bag_value + v) * ps(fires) * logi((t_end - tn) / 10.0)
            opts.append((sc, ("get", k) if free_ok else ("get", k, True)))
        if not opts:
            return ("home", True) if has_bag else None
        best = opts[0]
        for o in opts[1:]:
            if o[0] > best[0]:
                best = o
        if not has_bag and best[0] < 0.3:
            return None
        if has_bag and best[0] <= 0.0:
            return ("home", True)
        return best[1]

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = int(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share") or self.end_share)
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = list(obs.get("bag") or [])
        bag_value = float(obs.get("bag_value") or 0.0)
        health = float(obs.get("health") or 0.0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
        home = obs.get("home") or {}
        ht = home.get("ticks")
        walk, pick, drop, iloss = self.walk, self.pick_t, self.drop_t, self.iloss

        force_fire = False
        if last is not None and result is not None and not result.get("done", True):
            if (result.get("ticks") or 0) <= 0:
                self.fail_streak += 1
            else:
                self.fail_streak = 0
            if self.fail_streak >= 4:
                return None
            c0 = last[0]
            if c0 == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    force_fire = True
            elif c0 == "get" and len(last) > 1:
                k = last[1]
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(k)
                else:
                    self.skip_free.add(k)
        else:
            self.fail_streak = 0

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]
        if not bag and not floor:
            return None

        # time until the episode ends
        tl = obs.get("ticks_left")
        if tl is None:
            tl = 500 - tick
        t_end = float(tl)
        old = None
        for t, s in self.hist:
            if t >= tick - 60:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 15 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, 0.9 * (end_share - share) / rate)

        grid = obs.get("grid") or {}
        openc = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        stand = openc | burning
        fire_cells = stand | set(tuple(it["cell"]) for it in items if it.get("cell"))
        safe_from = grid.get("safe_rows_from", 11)
        free = stand - burning
        safe_all = [c for c in stand if c[1] >= safe_from]
        safe_free = [c for c in safe_all if c not in burning]

        fs = self._learn_fire(tick, burning, fire_cells)
        fsb = 1.4 * fs
        fsi = 1.2 * fs

        fd = bfs(burning, fire_cells) if burning else {}

        def FD(c):
            return fd.get(c, 60)

        # ---------------- trapped with a bag ----------------
        if bag and (ht is None or force_fire):
            return self._fire_branch(True, bag_value, health, rc, stand, burning,
                                     safe_all, floor, t_end)
        if bag and health < 30:
            return ("home",)

        dhome = bfs(safe_free, free)
        S = {}
        heap = []
        for c in safe_free:
            v = FD(c)
            S[c] = v
            heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if S.get(c, -1) > v:
                continue
            for di, dj in NB4:
                m = (c[0] + di, c[1] + dj)
                if m in free:
                    cand = min(v, FD(m))
                    if cand > S.get(m, -1):
                        S[m] = cand
                        heapq.heappush(heap, (-cand, m))

        def rk_of(c):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in free:
                        out.append(n)
            return out

        C = []
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            rk = rk_of(c)
            if not rk:
                continue
            hs = [dhome[x] for x in rk if x in dhome]
            if not hs:
                continue
            v = float(it.get("value") or 0.0)
            st = float(it.get("start") or v)
            burn = bool(it.get("burning")) or c in burning
            fmax = max(FD(x) for x in rk)
            fdl = min(fmax, FD(c) + 1)
            Sk = max(S.get(x, 0) for x in rk)
            h = min(hs)
            C.append({
                "id": k, "rk": rk, "v": v, "st": st,
                "tr": max(0.0, float(tg) - pick),
                "h": h, "home_t": h * walk + drop,
                "S": Sk, "scS": 10.0 + 0.35 * fsb * math.sqrt(max(Sk, 1)),
                "dl": fdl * fsi, "scd": 10.0 + 0.35 * fsi * math.sqrt(max(fdl, 1)),
                "fdt": 0.0 if burn else FD(c) * fsi,
            })
        if len(C) > 8:
            C.sort(key=lambda d: -d["v"] / (d["tr"] + 30.0))
            C = C[:8]
        n = len(C)

        if n == 0:
            if bag:
                return ("home",)
            return self._fire_branch(False, 0.0, health, rc, stand, burning,
                                     safe_all, floor, t_end)

        D = [[None] * n for _ in range(n)]
        for i in range(n):
            B = bfs(C[i]["rk"], free)
            for j in range(n):
                if i == j:
                    continue
                ds = [B[x] for x in C[j]["rk"] if x in B]
                if ds:
                    D[i][j] = min(ds)

        if rc in S:
            Sr = S[rc]
        else:
            Sr = 0
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    m = (rc[0] + di, rc[1] + dj)
                    if m in S and S[m] > Sr:
                        Sr = S[m]
        scR = 10.0 + 0.35 * fsb * math.sqrt(max(Sr, 1))

        used = [False] * n
        best = [-1e18, None]
        dmax = 5 if n <= 6 else 4
        has_bag = bool(bag)

        def future(T, p):
            if p < 1e-4:
                return 0.0
            tot = 0.0
            for j in range(n):
                if used[j]:
                    continue
                c = C[j]
                go = T + c["h"] * walk
                back = go + pick + c["home_t"]
                if back > t_end:
                    continue
                tot += c["v"] * logi((c["dl"] - go) / c["scd"]) * \
                    logi((c["S"] * fsb - back) / c["scS"])
            return 0.8 * tot * p

        def rec(pos, t, val, depth, first):
            if pos < 0:
                hm = ht if has_bag else None
                Sp, scp = Sr, scR
            else:
                c = C[pos]
                hm = c["home_t"]
                Sp, scp = c["S"], c["scS"]
            if hm is not None:
                T = t + hm
                p = logi((Sp * fsb - T) / scp) * logi((t_end - T - 3.0) / 10.0)
                sc = p * (bag_value + val) + future(T, p)
                if sc > best[0]:
                    best[0] = sc
                    best[1] = first
            if depth >= dmax:
                return
            for j in range(n):
                if used[j]:
                    continue
                c = C[j]
                if pos < 0:
                    arr = t + c["tr"]
                else:
                    d = D[pos][j]
                    if d is None:
                        continue
                    arr = t + d * walk
                if arr + pick > t_end:
                    continue
                pj = logi((c["dl"] - arr) / c["scd"])
                vj = c["v"] - c["st"] * iloss * max(0.0, arr - c["fdt"])
                if vj * pj < 0.05:
                    continue
                used[j] = True
                rec(j, arr + pick, val + pj * vj, depth + 1,
                    first if first is not None else C[j]["id"])
                used[j] = False

        rec(-1, 0.0, 0.0, 0, None)

        if best[1] is not None:
            return ("get", best[1])
        if has_bag:
            return ("home",)
        return self._fire_branch(False, 0.0, health, rc, stand, burning,
                                 safe_all, floor, t_end)
```