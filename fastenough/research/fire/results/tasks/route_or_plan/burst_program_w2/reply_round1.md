The recorded games point to four changes:

- **Order of fetching.** The planner goes first for the items whose surroundings will burn soonest, usually beyond the partition. It sweeps back toward the safe strip and usually banks once. The previous program fetched near, valuable items first and lost the far half.
- **Banking.** The previous program walked home whenever its rough "way home" margin tripped. That happened early and often, and many trips carried little.
- **Short plans instead of single picks.** At each decision this program searches, depth- and node-limited, over short sequences of get/home. It uses a fire-arrival estimate per cell: distance from the fire times a spread speed measured from the fire's own growth. It also uses wading-aware walking times and an estimate of when the episode ends from the burning-share trend.
- **Rules a plan must meet.** An item counts only if some cell in reach of it is predicted still unburnt on arrival. Its value at pick time includes predicted fire loss and the loss from standing in water. A plan's bag counts only if its walk home finishes before the bottleneck of that route is predicted to burn and before the estimated end.
- **What it executes.** It runs the first step of the best plan and re-plans after every command. Plans are ranked by value banked, then by earlier finish.
- **Burst.** Wet cells block the fire in the arrival estimate, and walks out of water cost `slow` times more. Items in water are treated as urgent.
- **Safety rules kept.** It heads home at once if it is in fire, health is low, time is short, or the fire-free route home is gone (then home through fire). Fetching through fire is kept only with a stricter health margin.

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
        self.skip_free = set()
        self.skip_fire = set()
        self.hist = []
        self.source = None
        self.t0 = None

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
        tick = float(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        self.hist.append((tick, share))
        end_share = float(obs.get("end_share", self.end_share) or self.end_share)

        grid = obs["grid"]
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_cells = set(tuple(c) for c in grid.get("open") or []) | burning
        safe_from = grid.get("safe_rows_from", 11)
        if self.source is None and burning:
            self.source = set(burning)
            self.t0 = tick

        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        health = float(obs.get("health", 100) or 0)
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell"))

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

        # ---------------- flood ----------------
        flood = obs.get("flood")
        wet = set()
        slow = 1.0
        wloss = 0.0
        if isinstance(flood, dict):
            w = flood.get("wet")
            if isinstance(w, (list, tuple)):
                for c in w:
                    try:
                        wet.add((int(c[0]), int(c[1])))
                    except Exception:
                        pass
            slow = float(flood.get("slow", 2) or 2)
            wloss = float(flood.get("item_loss_per_tick", 0.01) or 0.0)

        walk = self.walk

        def wcost(c):
            return walk * slow if c in wet else walk

        # ---------------- end of episode estimate ----------------
        tl = obs.get("ticks_left")
        if tl is None:
            tl = 500 - tick
        t_cap = tick + float(tl)
        t_end = t_cap
        old = None
        for t, s in self.hist:
            if t >= tick - 60:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, tick + (end_share - share) / rate)

        # ---------------- fire distance and speed ----------------
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in fd and n not in wet:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        fs = 10.0
        if self.source and self.t0 is not None:
            el = tick - self.t0
            if el >= 25:
                ds = {}
                dq = deque()
                for c in self.source:
                    ds[c] = 0
                    dq.append(c)
                while dq:
                    c = dq.popleft()
                    for di, dj in NB4:
                        n = (c[0] + di, c[1] + dj)
                        if n in open_cells and n not in ds:
                            ds[n] = ds[c] + 1
                            dq.append(n)
                r = 0
                for c in burning:
                    if c in ds and ds[c] > r:
                        r = ds[c]
                fs = max(5.0, min(20.0, el / (r + 0.5)))

        def fa(c):
            d = fd.get(c)
            if d is None:
                return INF
            return tick + d * fs

        passable = set(c for c in open_cells if c not in burning)
        safe = [c for c in passable if c[1] >= safe_from]

        def dij(sources):
            dist, lab, h = {}, {}, []
            for s in sources:
                if s in passable and s not in dist:
                    dist[s] = 0.0
                    lab[s] = s
                    h.append((0.0, s))
            heapq.heapify(h)
            while h:
                d, c = heapq.heappop(h)
                if d > dist.get(c, INF):
                    continue
                for di, dj in NB4:
                    n = (c[0] + di, c[1] + dj)
                    if n in passable:
                        nd = d + wcost(n)
                        if nd < dist.get(n, INF):
                            dist[n] = nd
                            lab[n] = lab[c]
                            heapq.heappush(h, (nd, n))
            return dist, lab

        H, hlab = dij(safe)

        # maximin fire distance along the best route home
        S = {}
        heap = []
        for c in safe:
            v = fd.get(c, 99)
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
                    cand = min(v, fd.get(n, 99))
                    if cand > S.get(n, -1):
                        S[n] = cand
                        heapq.heappush(heap, (-cand, n))

        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---------------- protect the bag ----------------
        if bag:
            if ht is None:
                return ("home", True)
            if robot.get("in_fire"):
                return ("home",)
            if health < 40:
                return ("home",)
            if tick + ht >= min(t_end, t_cap) - 5:
                return ("home",)

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]

        if not bag and not floor:
            return None

        # ---------------- item information ----------------
        info = []
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            reach = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in passable:
                        reach.append(n)
            if not reach:
                continue
            D, _ = dij(reach)
            stand = min(reach, key=lambda n: (H.get(n, INF), n))
            info.append({
                "id": k, "D": D, "stand": stand, "tg": float(tg),
                "fa_reach": max(fa(n) for n in reach),
                "fa_item": fa(c),
                "v": float(it.get("value") or 0.0),
                "start": float(it.get("start") or it.get("value") or 0.0),
                "burning": bool(it.get("burning")),
                "wet": bool(it.get("in_water")),
            })

        pick_t = self.pick_t
        drop_t = self.drop_t
        iloss = self.iloss

        def run_search(fsf, mscale):
            def vat(it, tp):
                v = it["v"]
                st = it["start"]
                if it["burning"]:
                    v -= st * iloss * (tp - tick)
                else:
                    fi = it["fa_item"]
                    if fi != INF:
                        fi = tick + (fi - tick) * fsf
                        if fi < tp:
                            v -= st * iloss * (tp - fi)
                if it["wet"]:
                    v -= st * wloss * (tp - tick)
                return v

            def leg(pos, t, it, first):
                if first:
                    wt = max(0.0, it["tg"] - pick_t)
                else:
                    d = it["D"].get(pos)
                    if d is None:
                        return None
                    wt = d
                ta = t + wt
                far = it["fa_reach"]
                if far != INF:
                    far = tick + (far - tick) * fsf
                    if ta > far - mscale * (6.0 + 0.12 * (ta - tick)):
                        return None
                tp = ta + pick_t
                if tp > t_cap - 5:
                    return None
                val = vat(it, tp)
                if val <= 0.02:
                    return None
                return tp, val, far - ta

            def home_leg(pos, t, first):
                if first:
                    if ht is None:
                        return None
                    tdone = t + float(ht)
                    if tdone > t_cap:
                        return None
                    return tdone, hlab.get(pos)
                hd = H.get(pos)
                if hd is None:
                    return None
                tdone = t + hd + drop_t
                if tdone > t_end - 5:
                    return None
                s = S.get(pos, 0)
                if s < 99:
                    close = tick + s * fs * fsf
                    if t + hd > close - mscale * (4.0 + 0.1 * (t - tick)):
                        return None
                return tdone, hlab.get(pos)

            best = [-1.0, None, INF]
            nodes = [0]
            widths = (99, 4, 3)

            def consider(score, t, act):
                if act is None:
                    return
                if score > best[0] + 1e-9 or (abs(score - best[0]) <= 1e-9 and t < best[2]):
                    best[0], best[1], best[2] = score, act, t

            def dfs(pos, t, bagv, banked, rem, act, depth, risk):
                nodes[0] += 1
                first = depth == 0
                hl = None
                if bagv > 0:
                    hl = home_leg(pos, t, first)
                    if hl is not None:
                        consider(banked + bagv - 0.00005 * risk, hl[0], act or ("home",))
                else:
                    consider(banked - 0.00005 * risk, t, act)
                ub = banked + bagv + sum(info[i]["v"] for i in rem)
                if ub <= best[0] + 1e-9 or nodes[0] > 3000:
                    return
                ch = []
                for i in rem:
                    it = info[i]
                    r = leg(pos, t, it, first)
                    if r is None:
                        continue
                    tp, val, slack = r
                    sl = slack if slack != INF else 200.0
                    pr = val / (tp - t + 10.0) * (1.0 + 25.0 / (max(sl, 0.0) + 25.0))
                    ch.append((pr, i, tp, val))
                ch.sort(key=lambda x: (-x[0], x[1]))
                lim = widths[depth] if depth < len(widths) else 2
                for pr, i, tp, val in ch[:lim]:
                    it = info[i]
                    dfs(it["stand"], tp, bagv + val, banked,
                        tuple(j for j in rem if j != i),
                        act or ("get", it["id"]), depth + 1, risk + bagv * (tp - t))
                if bagv > 0 and hl is not None and hl[1] is not None and rem:
                    dfs(hl[1], hl[0], 0.0, banked + bagv, rem,
                        act or ("home",), depth + 1, risk + bagv * (hl[0] - t))

            dfs(rc, tick, bag_value, 0.0, tuple(range(len(info))), None, 0, 0.0)
            return best

        best = run_search(1.0, 1.0)
        if best[1] is not None and (best[0] > 0.01 or bag):
            return best[1]
        if not bag:
            best = run_search(1.6, 0.5)
            if best[1] is not None and best[0] > 0.01:
                return best[1]
        if bag:
            return ("home",)

        # ---------------- empty bag: through fire ----------------
        if health < 60:
            return None

        def fire_dij(sources):
            dist = {}
            h = []
            for c in sources:
                if c not in open_cells:
                    continue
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
                    if n in open_cells:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        from_robot = fire_dij([rc])
        to_safe = fire_dij([c for c in open_cells if c[1] >= safe_from])
        bestk, bests = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        rcs.append(n)
            go = [from_robot[n] for n in rcs if n in from_robot]
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            cost = fires * walk * self.hloss * 2.0 + 12
            if health - cost < 35:
                continue
            t_need = steps * walk * (1.3 if wet else 1.0) + pick_t + drop_t
            if tick + t_need + 25 > min(t_end, t_cap):
                continue
            value = float(it.get("value") or 0.0)
            if value < 1.5:
                continue
            score = value / (t_need + 5.0 + cost)
            if bests is None or score > bests:
                bestk, bests = k, score
        if bestk is not None:
            return ("get", bestk, True)
        return None
```