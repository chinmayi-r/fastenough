The recorded games show four things:

- **Batching pays.** The planner fills the bag over many picks and banks once. The reflex walks home after every pick and wastes that time.
- **Order matters.** It fetches first what the fire will soon cut off: items beyond the partition and items near the fire. It leaves items near the safe strip for last.
- **Bags were lost to fire routes home.** In rooms 103, 105, 106 and 109 the bag was lost on a fire route home after a run through fire. In 103 and 106 the robot kept picking even though no fire-free way home was left.
- **Fire crossings with an empty bag cost nothing banked.** Dying after banking keeps the score.

What this program does:

- It predicts when each cell will burn. The spread speed comes from how far the fire has run so far, made a bit faster to be safe.
- From that it computes, for every cell, the latest time the robot can stand there and still reach the safe strip and bank.
- It searches all pick orders (a small search over which items are taken, with optional trips home). It takes a pick only if banking stays possible afterwards, with a safety margin that grows with the value in the bag. Burning items lose value as they wait.
- With an empty bag, it treats any fetch as free: an ordinary route if one exists, otherwise through fire if health covers the estimated crossing there and back.
- With a loaded bag and no fire-free route home, it heads home through fire at once.
- It never repeats a command that just failed.

```python
import heapq
from collections import deque

D4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
BIG = 10 ** 9


def bfs(sources, passable):
    dist = {}
    q = deque()
    for s in sources:
        if s in passable and s not in dist:
            dist[s] = 0
            q.append(s)
    while q:
        c = q.popleft()
        d = dist[c] + 1
        for dx, dy in D4:
            n = (c[0] + dx, c[1] + dy)
            if n in passable and n not in dist:
                dist[n] = d
                q.append(n)
    return dist


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.origin = None
        self.t_origin = 0
        self.hist = []
        self.fail_get = set()
        self.fail_fire = set()

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            self._record(obs)
        except Exception:
            pass
        try:
            cmd = self._decide(obs)
        except Exception:
            cmd = self._fallback(obs)
        return self._guard(obs, cmd)

    def _record(self, obs):
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is None or res is None or res.get("done"):
            return
        if last[0] == "get" and len(last) >= 2:
            if len(last) >= 3 and last[2] is True:
                self.fail_fire.add(last[1])
            else:
                self.fail_get.add(last[1])

    def _guard(self, obs, cmd):
        try:
            last, res = obs.get("last_command"), obs.get("last_result")
            if cmd is None or last is None or res is None or res.get("done"):
                return cmd
            if list(cmd) == list(last):
                if cmd[0] == "home" and len(cmd) == 1 and obs.get("bag"):
                    return ("home", True)
                return None
            return cmd
        except Exception:
            return cmd

    def _fallback(self, obs):
        try:
            if obs["bag"]:
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            todo = [i for i in obs["items"]
                    if i["where"] == "floor" and i["value"] > 0
                    and i.get("ticks_to_get") is not None and i["id"] not in self.fail_get]
            if not todo:
                return None
            best = max(todo, key=lambda i: i["value"] / (i["ticks_to_get"] + 10.0))
            return ("get", best["id"])
        except Exception:
            return None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs["tick"]
        costs = obs.get("costs") or {}
        walk = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        loss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        g = obs["grid"]
        nx, ny = g["nx"], g["ny"]
        walls = set(tuple(c) for c in g["walls"])
        burning = set(tuple(c) for c in g["burning"])
        open_ = set(tuple(c) for c in g["open"])
        safe_from = g["safe_rows_from"]
        free = open_ - burning
        nonwall = set((i, j) for i in range(nx) for j in range(ny)) - walls
        robot = tuple(obs["robot"]["cell"])
        bag = obs["bag"]
        bag_value = float(obs.get("bag_value") or 0.0)
        health = obs.get("health", 100)
        total = float(obs.get("total_value") or 1.0) or 1.0
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        # ---- fire speed estimate (ticks per cell of the fast front)
        if burning and self.origin is None:
            self.origin = set(burning)
            self.t_origin = tick
        fire_dist = bfs(burning, nonwall) if burning else {}
        if self.origin:
            od = bfs(self.origin, nonwall)
            R = max([od.get(c, 0) for c in burning] or [0])
            tpc = (tick - self.t_origin + 30.0) / (R + 2.0)
        else:
            tpc = 15.0
        tpc = min(40.0, max(5.0, tpc))
        tpc_s = 0.8 * tpc

        def ign(c):
            d = fire_dist.get(c)
            return BIG if d is None else tick + tpc_s * d

        # ---- end of episode estimate
        share = float(obs.get("burning_share") or 0.0)
        end = float(obs.get("end_share") or 0.5)
        self.hist.append((tick, share))
        avg = share / tick if tick > 0 else 0.0
        recent = 0.0
        for (t0, s0) in reversed(self.hist):
            if tick - t0 >= 40:
                recent = (share - s0) / float(tick - t0)
                break
        rate = max(avg, recent) * 1.3
        t_share = tick + max(0.0, end - share - 0.01) / rate if rate > 1e-6 else BIG
        T_end = min(tick + obs.get("ticks_left", 500), t_share) - 3

        # ---- loaded bag, no fire-free way home: go now
        if bag and home_ticks is None:
            return ("home", True)

        # ---- latest time to stand on each cell and still bank
        L = {}
        heap = []
        safe_cells = [c for c in free if c[1] >= safe_from]
        for c in safe_cells:
            v = min(ign(c), T_end) - drop_t
            L[c] = v
            heap.append((-v, c))
        heapq.heapify(heap)
        done = set()
        while heap:
            nv, c = heapq.heappop(heap)
            if c in done:
                continue
            done.add(c)
            v = -nv
            for dx, dy in D4:
                n = (c[0] + dx, c[1] + dy)
                if n in free and n not in done:
                    cand = min(ign(n), v - walk)
                    if cand > L.get(n, -BIG):
                        L[n] = cand
                        heapq.heappush(heap, (-cand, n))
        dist_home = bfs(safe_cells, free)

        # ---- candidates
        cands = []
        for it in obs["items"]:
            if it.get("where") != "floor" or it.get("value", 0) <= 0.01:
                continue
            if it["id"] in self.fail_get or it.get("ticks_to_get") is None:
                continue
            if it.get("kind", "item") == "person":
                continue
            c = tuple(it["cell"])
            reach = [(c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            reach = [x for x in reach if x in L and x in dist_home]
            if not reach:
                continue
            p = c if c in reach else max(reach, key=lambda x: L[x])
            cands.append({
                "id": it["id"], "cell": c, "reach": reach, "p": p, "L": L[p],
                "hd": dist_home[p], "tget": it["ticks_to_get"],
                "v0": float(it["value"]), "s": float(it.get("start", it["value"])),
                "burn": bool(it.get("burning")), "ig": ign(c),
            })
        N = len(cands)
        trav = [[None] * N for _ in range(N)]
        for a in range(N):
            da = bfs([cands[a]["p"]], free)
            for b in range(N):
                if a == b:
                    continue
                ds = [da[r] for r in cands[b]["reach"] if r in da]
                trav[a][b] = walk * min(ds) if ds else None
        for b in range(N):
            ds = [dist_home[r] for r in cands[b]["reach"] if r in dist_home]
            cands[b]["fromhome"] = walk * min(ds) if ds else None

        def vat(cb, t):
            if cb["burn"]:
                v = cb["v0"] - loss * cb["s"] * (t - tick)
            elif cb["ig"] < BIG / 2:
                v = cb["v0"] - loss * cb["s"] * max(0.0, t - cb["ig"])
            else:
                v = cb["v0"]
            return max(0.0, v)

        def home_time(pos):
            if pos == -1:
                return home_ticks if home_ticks is not None else 0
            if pos >= 0:
                return walk * cands[pos]["hd"] + drop_t
            return 0

        # ---- search over pick orders
        start = (0, -1, float(tick), bag_value, 0.0, None)
        best = start
        best_key = (round(bag_value, 4), -(tick + (home_time(-1) if bag_value > 0 else 0)))
        frontier = [start]
        for _ in range(2 * N + 1):
            nxt = {}

            def put(ns):
                key = (ns[0], ns[1], ns[3] > 0)
                old = nxt.get(key)
                if old is None or (ns[3] + ns[4], -ns[2]) > (old[3] + old[4], -old[2]):
                    nxt[key] = ns

            for (mask, pos, t, bg, bk, first) in frontier:
                if bg > 0 and pos != -2:
                    if pos == -1 and home_ticks is None:
                        pass
                    else:
                        put((mask, -2, t + home_time(pos), 0.0, bk + bg, first or ("home",)))
                for b in range(N):
                    if (mask >> b) & 1:
                        continue
                    cb = cands[b]
                    if pos == -1:
                        tr = cb["tget"] - pick_t
                    elif pos == -2:
                        tr = cb["fromhome"]
                    else:
                        tr = trav[pos][b]
                    if tr is None:
                        continue
                    tp = t + max(0, tr) + pick_t
                    v = vat(cb, tp)
                    if v <= 0.05:
                        continue
                    nb = bg + v
                    margin = 8.0 + 25.0 * nb / total
                    if tp + margin > cb["L"]:
                        continue
                    put((mask | (1 << b), b, tp, nb, bk, first or ("get", cb["id"])))
            if not nxt:
                break
            frontier = sorted(nxt.values(), key=lambda s: (-(s[3] + s[4]), s[2]))[:400]
            for s in frontier:
                fin = s[2] + (home_time(s[1]) if s[3] > 0 else 0)
                k = (round(s[3] + s[4], 4), -fin)
                if k > best_key:
                    best_key = k
                    best = s

        if best[5] is not None:
            return best[5]
        if bag:
            return ("home",) if home_ticks is not None else ("home", True)

        # ---- empty bag: any fetch is a free option
        todo = [i for i in obs["items"]
                if i.get("where") == "floor" and i.get("value", 0) > 0.05
                and i.get("ticks_to_get") is not None and i["id"] not in self.fail_get]
        if todo:
            b = max(todo, key=lambda i: i["value"] / (i["ticks_to_get"] + 10.0))
            return ("get", b["id"])

        # ---- empty bag, only through fire
        def fire_map(sources):
            dist = {}
            hp = []
            for s in sources:
                if s not in dist:
                    dist[s] = 0
                    hp.append((0, s))
            heapq.heapify(hp)
            while hp:
                d, c = heapq.heappop(hp)
                if d > dist.get(c, BIG):
                    continue
                for dx, dy in D4:
                    n = (c[0] + dx, c[1] + dy)
                    if n in open_:
                        nd = d + 1 + (1000 if n in burning else 0)
                        if nd < dist.get(n, BIG):
                            dist[n] = nd
                            heapq.heappush(hp, (nd, n))
            return dist

        fr = fire_map([robot])
        fh = fire_map([c for c in open_ if c[1] >= safe_from])
        options = []
        for it in obs["items"]:
            if it.get("where") != "floor" or it.get("value", 0) <= 0.05:
                continue
            if it["id"] in self.fail_fire or it.get("kind", "item") == "person":
                continue
            c = tuple(it["cell"])
            bestc = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (c[0] + dx, c[1] + dy)
                    if r in fr and r in fh:
                        tot = fr[r] + fh[r]
                        if bestc is None or tot < bestc:
                            bestc = tot
            if bestc is None:
                continue
            fires, steps = bestc // 1000, bestc % 1000
            need = fires * walk * hloss
            if health > 1.5 * need + 15 and tick + steps * walk + pick_t + drop_t + 15 < T_end:
                options.append((it["value"], -need, it["id"]))
        if options:
            options.sort(reverse=True)
            return ("get", options[0][2], True)
        return None
```