The recorded games show three main losses, and the program below addresses each one:

- **Bug in the home check.** `obs["home"]` is never None; with no fire-free route it is a dict whose ticks are None. The old program therefore sent `("home",)`, which fails. It now checks the ticks and goes `("home", True)` at once, as the planner always did.
- **Wrong pick order.** The planner fetches items near the fire first and leaves items near the safe strip for the way back. The new program plans the whole trip: it forecasts when fire reaches each cell, computes the latest time it can leave each cell and still get home, and searches all item orders (subset DP, at most 9 items). It then executes the first item of the plan worth the most, with a small time penalty.
- **Banking too early.** One trip collects everything the forecast allows; the robot banks only when no further item fits.
- **Extinguisher, to stop decay.** A burning item worth 2 or more that the plan cannot include is sprayed, if the extinguisher is cheap to reach.
- **Extinguisher, to open routes.** With an empty bag, the program sprays to open a route to items cut off by fire, or crosses fire if health allows.
- **Kept from before:** failed commands are banned for a while, the fire speed is calibrated from observation, and the deadline is set from the burn rate.

```python
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _key(cmd):
    out = []
    for x in cmd:
        if isinstance(x, list):
            x = tuple(x)
        out.append(x)
    return tuple(out)


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4) or 4
        self.pick = costs.get("pick_ticks", 10) or 10
        self.drop = costs.get("drop_ticks", 5) or 5
        self.loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        self.banned = {}
        self.hist = []
        self.ests = [10.0]
        self.T = 9.0
        self.prevF = None
        self.prevB = None
        self.prev_tick = None
        self.last_tick = None
        self.same = 0

    def is_banned(self, cmd, tick):
        return self.banned.get(_key(cmd), -1) >= tick

    def tbfs(self, start, openc, F, safe_from, T, M):
        arr = {start: 0}
        q = deque([start])
        while q:
            c = q.popleft()
            t = arr[c]
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in arr or n not in openc:
                    continue
                tn = t + self.tpc
                f = F.get(n)
                if f is not None and (f == 0 or tn > f * T - M):
                    continue
                arr[n] = tn
                q.append(n)
        return arr

    @staticmethod
    def bfs(starts, cells):
        d = {}
        q = deque()
        for s in starts:
            if s in cells and s not in d:
                d[s] = 0
                q.append(s)
        while q:
            c = q.popleft()
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in cells and n not in d:
                    d[n] = d[c] + 1
                    q.append(n)
        return d

    def mf_path(self, start, is_target, openc, burning, P=10):
        dist = {start: 0}
        prev = {}
        h = [(0, start)]
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            if is_target(c):
                path = [c]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                path.reverse()
                return path
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n not in openc:
                    continue
                nd = d + 1 + (P if n in burning else 0)
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(h, (nd, n))
        return None

    @staticmethod
    def aim_on(path, burning):
        if not path:
            return None
        for i in range(1, len(path)):
            if path[i] in burning:
                return path[min(i + 1, len(path) - 1)]
        return None

    def ext_ok(self, obs, maxaway=8):
        ext = obs.get("extinguisher")
        if not ext:
            return False
        if (ext.get("charges") or 0) <= 0:
            return False
        if ext.get("held"):
            return True
        ca = ext.get("cells_away")
        return ca is not None and ca <= maxaway

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.same < 3:
                    return ("home", True)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs["tick"]
        if tick == self.last_tick:
            self.same += 1
        else:
            self.same = 0
            self.last_tick = tick

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            dur = 40 if last[0] in ("get", "spray", "take", "go") else 15
            self.banned[_key(last)] = tick + dur

        if self.same > 6:
            return ("wait", 5) if obs.get("ticks_left", 0) > 5 else None

        g = obs["grid"]
        safe_from = g.get("safe_rows_from", 11)
        burning = set(tuple(c) for c in g.get("burning", []))
        openc = set(tuple(c) for c in g.get("open", [])) | burning
        free = openc - burning
        tpc = self.tpc

        # fire distance map (cells)
        F = {}
        dq = deque()
        for c in burning:
            F[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in openc and n not in F and n[1] < safe_from:
                    F[n] = F[c] + 1
                    dq.append(n)

        # fire speed calibration
        if self.prevF is not None and self.prev_tick is not None and tick > self.prev_tick:
            newly = burning - self.prevB
            ds = [self.prevF.get(c) for c in newly]
            ds = [d for d in ds if d]
            if ds and tick - self.prev_tick >= 8:
                est = (tick - self.prev_tick) / float(max(ds))
                self.ests.append(est)
                self.ests = self.ests[-4:]
                self.T = max(4.0, min(15.0, 0.85 * sum(self.ests) / len(self.ests)))
        if self.prev_tick != tick:
            self.prevF, self.prevB, self.prev_tick = F, burning, tick
        T = self.T

        # deadline
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.hist.append((tick, share))
        t_end = INF
        old = None
        for (t, s) in self.hist:
            if tick - 60 <= t < tick - 9:
                old = (t, s)
                break
        if old is not None and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            t_end = max(0.0, (end - share) / rate * 0.7)
        deadline = min(obs.get("ticks_left", 500), t_end) - 6

        def fa(c):
            if c in burning:
                return 0.0
            f = F.get(c)
            return f * T if f is not None else INF

        def Mf(t):
            return 6.0 + 0.12 * t

        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        health = obs.get("health", 100)
        hobs = obs.get("home") or {}
        home_ok = hobs.get("ticks") is not None
        is_safe = lambda c: c[1] >= safe_from

        # static home distance and latest departure time L
        safe_cells = [c for c in free if c[1] >= safe_from]
        homeD = self.bfs(safe_cells, free)
        L = {}
        h = []
        for c in safe_cells:
            L[c] = 1e9
            h.append((-1e9, c))
        heapq.heapify(h)
        while h:
            nl, c = heapq.heappop(h)
            l = -nl
            if l < L.get(c, -INF):
                continue
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n not in free or n[1] >= safe_from:
                    continue
                fn = fa(n)
                lim = fn - Mf(fn) if fn < INF else INF
                cand = min(lim, l - tpc)
                if cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(h, (-cand, n))

        arrR = self.tbfs(robot, openc, F, safe_from, T, 6.0)

        allitems = [it for it in obs.get("items", [])
                    if it.get("where") == "floor" and it.get("kind", "item") != "person"]
        cands = [it for it in allitems
                 if it.get("value", 0) > 0.05 and not self.is_banned(("get", it["id"]), tick)]
        cands.sort(key=lambda it: -it.get("value", 0))
        cands = cands[:9]

        def reach_of(ic, cells):
            return [(ic[0] + dx, ic[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if (ic[0] + dx, ic[1] + dy) in cells]

        recs = []
        for it in cands:
            ic = tuple(it["cell"])
            rs = reach_of(ic, free)
            if not rs:
                continue
            stand = ic if ic in free else min(rs, key=lambda r: homeD.get(r, 999))
            ta = min([arrR[r] for r in rs if r in arrR] or [INF])
            recs.append({"it": it, "ic": ic, "rs": rs, "stand": stand, "ta0": ta})
        n = len(recs)
        dists = [self.bfs([r["stand"]], free) for r in recs]
        dmat = [[INF] * n for _ in range(n)]
        for a in range(n):
            da = dists[a]
            for b in range(n):
                if a != b:
                    dmat[a][b] = min([da[r] for r in recs[b]["rs"] if r in da] or [INF])
        fa_st = [fa(r["stand"]) for r in recs]
        L_st = [L.get(r["stand"], -INF) for r in recs]
        hD_st = [homeD.get(r["stand"]) for r in recs]

        def val(i, t):
            it = recs[i]["it"]
            v = it["value"]
            lp = self.loss * it.get("start", v)
            if it.get("burning"):
                return v - lp * t
            fi = fa(recs[i]["ic"])
            if t > fi:
                v -= lp * (t - fi)
            return v

        S = [dict() for _ in range(1 << n)] if n else []
        for i in range(n):
            ta = recs[i]["ta0"]
            if ta == INF or ta > fa_st[i] - Mf(ta):
                continue
            td = ta + self.pick
            if td > L_st[i]:
                continue
            v = val(i, td)
            if v < 0.05:
                continue
            S[1 << i][i] = (td, v, i)
        for mask in range(1, 1 << n):
            sm = S[mask]
            if not sm:
                continue
            for lastn, (t, V, first) in list(sm.items()):
                for j in range(n):
                    if (mask >> j) & 1:
                        continue
                    d = dmat[lastn][j]
                    if d == INF:
                        continue
                    ta = t + d * tpc
                    if ta > fa_st[j] - Mf(ta):
                        continue
                    td = ta + self.pick
                    if td > L_st[j]:
                        continue
                    v = val(j, td)
                    if v < 0.05:
                        continue
                    nm = mask | (1 << j)
                    o = S[nm].get(j)
                    if o is None or td < o[0] - 1e-9 or (abs(td - o[0]) < 1e-9 and V + v > o[1]):
                        S[nm][j] = (td, V + v, first)

        eps = 0.004
        best_first, best_mask = None, 0
        if bag:
            hr = homeD.get(robot)
            best_score = -eps * ((hr if hr is not None else 10) * tpc + self.drop)
        else:
            best_score = 0.0
        for mask in range(1, 1 << n):
            for lastn, (t, V, first) in S[mask].items():
                if hD_st[lastn] is None:
                    continue
                te = t + hD_st[lastn] * tpc + self.drop
                if te > deadline:
                    continue
                sc = V - eps * te
                if sc > best_score + 1e-9:
                    best_score, best_first, best_mask = sc, first, mask

        # rescue a burning valuable item the plan cannot take
        if self.ext_ok(obs, 4) and tick < deadline - 40:
            plan_ids = set(recs[i]["it"]["id"] for i in range(n) if (best_mask >> i) & 1)
            resc = None
            for it in allitems:
                if not it.get("burning") or it.get("value", 0) < 2.0:
                    continue
                if it["id"] in plan_ids:
                    continue
                ic = tuple(it["cell"])
                if self.is_banned(("spray", ic), tick):
                    continue
                if resc is None or it["value"] > resc["value"]:
                    resc = it
            if resc is not None:
                return ("spray", tuple(resc["cell"]))

        if best_first is not None:
            return ("get", recs[best_first]["it"]["id"])

        # bag in hand: bank it
        if bag:
            if home_ok and not self.is_banned(("home",), tick):
                return ("home",)
            if not self.is_banned(("home", True), tick):
                return ("home", True)
            if home_ok:
                return ("home",)
            return ("wait", 3) if obs.get("ticks_left", 0) > 3 else None

        # empty bag: reachable now, nothing to lose but time
        best, bests = None, 0.0
        for it in cands:
            if it.get("ticks_to_get") is None or it.get("value", 0) <= 0.1:
                continue
            ic = tuple(it["cell"])
            hd = min([homeD[r] for r in reach_of(ic, free) if r in homeD] or [INF])
            if hd == INF:
                continue
            tot = it["ticks_to_get"] + hd * tpc + self.drop
            if tot > deadline + 10:
                continue
            s = it["value"] / (tot + 12.0)
            if s > bests:
                best, bests = it, s
        if best is not None:
            return ("get", best["id"])

        # empty bag: items cut off by fire
        best, bests, binfo = None, 0.0, None
        for it in allitems:
            if it.get("value", 0) < 0.5:
                continue
            ic = tuple(it["cell"])
            rs = set(reach_of(ic, openc))
            if not rs:
                continue
            pin = self.mf_path(robot, lambda c: c in rs, openc, burning)
            if pin is None:
                continue
            pout = self.mf_path(pin[-1], is_safe, openc, burning)
            if pout is None:
                continue
            nb_in = sum(1 for c in pin[1:] if c in burning)
            nb_out = sum(1 for c in pout[1:] if c in burning)
            ln = len(pin) + len(pout)
            if ln * tpc + self.pick + self.drop > deadline:
                continue
            s = it["value"] / (ln * tpc + 15.0 + 20.0 * (nb_in + nb_out))
            if s > bests:
                best, bests, binfo = it, s, (pin, nb_in, nb_out)
        if best is not None:
            pin, nb_in, nb_out = binfo
            aim = self.aim_on(pin, burning)
            if nb_in > 0 and aim is not None and self.ext_ok(obs, 8) \
                    and not self.is_banned(("spray", tuple(aim)), tick):
                return ("spray", tuple(aim))
            dmg = (nb_in + nb_out) * tpc * self.hloss
            if pin[-1] in burning:
                dmg += self.pick * self.hloss
            if health > 1.6 * dmg + 20 and not self.is_banned(("get", best["id"], True), tick):
                return ("get", best["id"], True)

        return None
```