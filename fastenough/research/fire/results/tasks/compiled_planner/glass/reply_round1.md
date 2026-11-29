The recorded games show four things:

- **Fewer trips home.** The planner fills the bag and banks once, instead of walking home after every pick.
- **Far half first.** It crosses the glass doorway early, at 15 health a step, while the far half is still open. It comes back for the near items later.
- **The bag is lost when the doorway burns behind it.** In room 109 the robot went in, the doorway burned, and it lost the bag for a score of 0.
- **Failed commands get repeated.** A "get through fire" that returned "no route" was chosen 25 or more times in a row. In room 107 the last item was lost because the episode ended (half the floor burned) on the way home.

What this program does differently:

- **No repeated failures.** It remembers every command that failed and does not repeat it for 40 ticks.
- **Fire maps.** It builds its own maps of how far each cell is from the fire and how far it is from the safe strip, with and without stepping on glass. It also estimates how fast the fire front moves and how soon half the floor will burn.
- **Trip checks.** It plans one trip at a time: fetch an item, then get home. A trip is taken only if it fits in the time left, leaves enough health, and the doorway will not burn before the robot is back through it.
- **Order and banking.** Far-half items and items near the fire come first. The bag is banked before crossing into the far half if the safe strip is close. It also banks when the doorway is threatened, when time runs short, or when the next trip would put a bigger bag at risk.
- **Sweeping.** It sweeps the doorway glass when it is close, or when health is low, instead of stepping on it twice.

```python
import math
import heapq
from collections import deque

BIG = 10 ** 6
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))


def _key(x):
    if isinstance(x, (list, tuple)):
        return tuple(_key(y) for y in x)
    return x


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.failed = {}
        self.hist = []

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                try:
                    return ("home",) if obs.get("bag") else None
                except Exception:
                    return None

    # ------------------------------------------------------------------
    def _note_failure(self, obs):
        last = obs.get("last_command")
        res = obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.failed[_key(last)] = obs.get("tick", 0)

    def _failed(self, cmd, tick):
        t = self.failed.get(_key(cmd))
        return t is not None and tick - t < 40

    def _home_cmd(self, obs, tick):
        h = obs.get("home") or {}
        opts = []
        if h.get("ticks") is not None:
            opts.append(("home",))
        opts += [("home", "glass"), ("home", True, "glass"), ("home", True)]
        for o in opts:
            if not self._failed(o, tick):
                return o
        return ("wait", 5)

    def _fallback(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0)
        if obs.get("bag"):
            return self._home_cmd(obs, tick)
        best = None
        for it in obs.get("items") or []:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0:
                continue
            if it.get("ticks_to_get") is None:
                continue
            cmd = ("get", it["id"])
            if self._failed(cmd, tick):
                continue
            if best is None or it["value"] > best[0]:
                best = (it["value"], cmd)
        return best[1] if best else None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0) or 0
        grid = obs["grid"]
        nx = grid.get("nx", 16)
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        g = obs.get("glass") or {}
        glass = set(tuple(c) for c in (g.get("cells") or []))
        dmg = g.get("damage", 15) or 15
        costs = obs.get("costs") or {}
        tw = costs.get("ticks_per_cell", 4) or 4
        pick_t = costs.get("pick_ticks", 10) or 10
        drop_t = costs.get("drop_ticks", 5) or 5
        loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        health = obs.get("health", 100) or 0
        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0

        walkable = open_set | glass
        nonwall = walkable | burning
        passable = walkable - burning

        # ---- fire distance map
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for d in N4:
                n = (c[0] + d[0], c[1] + d[1])
                if n in nonwall and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        # ---- home maps (reverse Dijkstra), value = (pieces, steps)
        def home_map(allow_glass):
            dist = {}
            heap = []
            for c in passable:
                if c[1] >= safe_from and (allow_glass or c not in glass):
                    dist[c] = (0, 0)
                    heap.append(((0, 0), c))
            heapq.heapify(heap)
            while heap:
                k, c = heapq.heappop(heap)
                if dist.get(c) != k:
                    continue
                for d in N4:
                    n = (c[0] + d[0], c[1] + d[1])
                    if n not in passable:
                        continue
                    if n in glass and not allow_glass:
                        continue
                    nk = (k[0] + (1 if c in glass else 0), k[1] + 1)
                    if n not in dist or nk < dist[n]:
                        dist[n] = nk
                        heapq.heappush(heap, (nk, n))
            return dist

        hm_free = home_map(False)
        hm_glass = home_map(True)

        # ---- partition and doorway
        prow = None
        best_cnt = None
        for j in range(1, max(2, safe_from - 1)):
            cnt = sum(1 for i in range(nx) if (i, j) in nonwall)
            if best_cnt is None or cnt < best_cnt:
                best_cnt, prow = cnt, j
        if best_cnt is None or best_cnt > max(1, nx // 3) or best_cnt == 0:
            prow = None
        D = [c for c in nonwall if prow is not None and c[1] == prow]
        fd_door = min([fd.get(c, BIG) for c in D]) if D else BIG

        def far(c):
            return prow is not None and c[1] < prow

        def door_dist(c):
            if not D:
                return 0
            return min(abs(c[0] - d[0]) + abs(c[1] - d[1]) for d in D)

        # ---- time left estimate
        s = obs.get("burning_share", 0) or 0
        e = obs.get("end_share", 0.5) or 0.5
        ticks_left = obs.get("ticks_left", 500)
        if ticks_left is None:
            ticks_left = 500
        self.hist.append((tick, len(burning), s))
        rate = s / tick if tick > 0 else 0.0
        for (t0, n0, s0) in self.hist:
            if 20 <= tick - t0 <= 80:
                rate = max(rate, (s - s0) / float(tick - t0))
                break
        est = BIG
        if rate > 0:
            est = max(0.0, e - s) / (rate * 1.6)
        if s >= 0.05 and tick > 0:
            est2 = tick * (math.sqrt(e / s) - 1.0)
            est = 0.5 * (est + est2) if est < BIG else est2
        rem = min(float(ticks_left), 0.85 * est if est < BIG else float(BIG))

        # ---- fire front speed
        tpc = 10.0
        n_now = len(burning)
        for (t0, n0, s0) in self.hist:
            if 15 <= tick - t0 <= 80:
                dr = math.sqrt(n_now / 2.0) - math.sqrt(n0 / 2.0)
                if dr > 0.05:
                    tpc = (tick - t0) / dr
                break
        tpc = max(5.0, min(25.0, tpc))
        tpc_eff = 0.7 * tpc

        def door_ok(t_need):
            if fd_door >= BIG:
                return True
            return fd_door * tpc_eff > t_need + 10

        H = 1.0 if health > 60 else 2.0

        # ---- robot's own way home
        h = obs.get("home") or {}
        if h.get("ticks") is not None:
            th_now = h["ticks"]
        elif robot in hm_glass:
            th_now = hm_glass[robot][1] * tw + drop_t
        else:
            th_now = 0

        # ---- evaluate items
        best = None
        for it in obs.get("items") or []:
            if it.get("where") != "floor":
                continue
            if it.get("kind") not in (None, "item"):
                continue
            v = it.get("value", 0) or 0
            if v <= 0.05:
                continue
            k = it["id"]
            c = tuple(it["cell"])
            opts = []
            if it.get("ticks_to_get") is not None:
                opts.append((("get", k), it["ticks_to_get"], 0))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                p = og.get("pieces", 1) or 0
                opts.append((("get", k, "glass"), og["cells_away"] * tw + pick_t, p))
            opts = [o for o in opts if not self._failed(o[0], tick)]
            if not opts:
                continue
            cmd, t1, p1 = min(opts, key=lambda o: o[1] + o[2] * dmg * H)

            R = [(c[0] + a, c[1] + b) for a, b in N8]
            R = [r for r in R if r in passable]
            ret = []
            f = [hm_free[r][1] for r in R if r in hm_free]
            if f:
                ret.append((min(f) * tw + drop_t, 0))
            gl = [hm_glass[r] for r in R if r in hm_glass]
            if gl:
                pg, sg = min(gl)
                ret.append((sg * tw + drop_t, pg))
            if not ret:
                continue
            t2, p2 = min(ret, key=lambda o: o[0] + o[1] * dmg * H)
            t2 += tw  # slack

            burning_item = bool(it.get("burning"))
            # time
            if t1 + t2 > rem - 10:
                continue
            # health
            need = dmg * (p1 + p2) + (10 if burning_item else 0)
            if health - need < 15:
                continue
            # doorway
            if far(c):
                if not door_ok(t1 + tw * door_dist(c)):
                    continue
            elif far(robot):
                if not door_ok(tw * door_dist(robot)):
                    continue
            # value at pick
            start = it.get("start", v) or v
            v_at = v - (loss * start * t1 if burning_item else 0.0)
            if v_at <= 0.05:
                continue
            r_cells = fd.get(c, BIG)
            if far(c):
                r_cells = min(r_cells, fd_door)
            urg = 1.0 + 1.5 * math.exp(-min(r_cells, 50) / 4.0)
            if far(c):
                urg *= 2.0
            pri = v_at * urg / (t1 + p1 * dmg * H + 12.0)
            if best is None or pri > best["pri"]:
                best = {"pri": pri, "cmd": cmd, "t1": t1, "t2": t2, "v": v_at,
                        "cell": c, "glass": p1 > 0}

        # ---- with a bag: protect it
        if bag:
            if far(robot) and D and not door_ok(tw * door_dist(robot) + 10):
                return self._home_cmd(obs, tick)
            if th_now + 10 >= rem:
                return self._home_cmd(obs, tick)
            if best is None:
                return self._home_cmd(obs, tick)
            if best["t1"] + best["t2"] > 0.6 * rem and bag_value > best["v"]:
                return self._home_cmd(obs, tick)
            if (not far(robot)) and far(best["cell"]) and bag_value >= 2 \
                    and h.get("ticks") is not None and h["ticks"] <= 30:
                return self._home_cmd(obs, tick)

        if best is None:
            return self._home_cmd(obs, tick) if bag else None

        # ---- sweep the doorway glass when crossing over it
        if best["glass"] and D and far(robot) != far(best["cell"]):
            dg = [c for c in D if c in glass and c not in burning]
            dg = [c for c in dg if not self._failed(("clear", c), tick)]
            if dg:
                tgt = min(dg, key=lambda c: abs(c[0] - robot[0]) + abs(c[1] - robot[1]))
                dist = abs(tgt[0] - robot[0]) + abs(tgt[1] - robot[1])
                cheap = dist <= 3 and door_ok(dist * tw + 6 + 40)
                needy = health < 50 and dist <= 8 and door_ok(dist * tw + 6 + 20)
                if cheap or needy:
                    return ("clear", (tgt[0], tgt[1]))

        return best["cmd"]
```