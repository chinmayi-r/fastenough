The recorded games point to six changes:

1. **Never stop while items remain.** Several rooms ended early: the program returned None at ticks 87 to 159 with value still on the floor. Stopping is final, so it now waits in the safe strip, or walks there, and re-evaluates.
2. **Use the fire-and-glass command.** The planner wasted its time on "get, walking through fire", which keeps off glass, and the doorway is glass. When no other route exists, the program now uses `("get", k, True, "glass")`.
3. **Sweep the doorway early.** In rooms 105 and 107 the planner swept a doorway cell at the start (about 12 ticks). Every later crossing is then fire-free and costs no health, so the program sweeps when there is enough value beyond the partition.
4. **Check the way back before fetching.** Room 119's death and room 109's zero both came from a way home that closed. The program now estimates each trip out and back on its own grid. That estimate counts the time, the glass pieces stepped on, and the health lost to the fire's projected growth. A fetch is refused if the trip would leave too little health or time.
5. **Pick the home command from the estimate.** It chooses fire-free, then over glass, then through fire and glass.
6. **Carry several items per trip.** Like the planner, it banks only when time, health or the way home runs short.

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
        self.door_swept = False

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                try:
                    return ("home", True, "glass") if obs.get("bag") else ("wait", 10)
                except Exception:
                    return None

    # ------------------------------------------------------------------
    def _note_failure(self, obs):
        last = obs.get("last_command")
        res = obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.failed[_key(last)] = obs.get("tick", 0) or 0

    def _failed(self, cmd, tick):
        t = self.failed.get(_key(cmd))
        return t is not None and tick - t < 40

    def _home_cmd(self, obs, tick, est=None):
        h = obs.get("home") or {}
        est = est or {}
        opts = []
        if h.get("ticks") is not None:
            opts.append(("home",))
        if "glass" in est:
            opts.append(("home", "glass"))
        opts += [("home", True, "glass"), ("home", "glass"), ("home", True)]
        for o in opts:
            if not self._failed(o, tick):
                return o
        return ("wait", 3)

    def _fallback(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0) or 0
        if obs.get("bag"):
            return self._home_cmd(obs, tick)
        best = None
        left = False
        for it in obs.get("items") or []:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0:
                continue
            left = True
            if it.get("ticks_to_get") is None:
                continue
            cmd = ("get", it["id"])
            if self._failed(cmd, tick):
                continue
            if best is None or it["value"] > best[0]:
                best = (it["value"], cmd)
        if best:
            return best[1]
        return ("wait", 10) if left else None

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
        hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        health = obs.get("health", 100) or 0
        robot = tuple(obs["robot"]["cell"])
        in_safe = bool((obs.get("robot") or {}).get("in_safe"))
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0
        total_value = obs.get("total_value", 1) or 1

        walkable = open_set | glass
        nonwall = walkable | burning | {robot}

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
        ptpc = 0.75 * tpc

        def burn_at(c, t):
            f = fd.get(c, BIG)
            if f >= BIG:
                return False
            return f == 0 or f * ptpc <= t

        lam = 0.4 if health > 70 else (1.0 if health > 40 else 2.5)

        def dij(starts, t0, fire, gl, lw):
            dist = {}
            heap = []
            for c in starts:
                if c in nonwall:
                    dist[c] = (0.0, 0, 0.0)
                    heap.append((0.0, 0, 0.0, c))
            heapq.heapify(heap)
            while heap:
                cst, tk, hp, c = heapq.heappop(heap)
                if dist.get(c, (BIG,))[0] < cst:
                    continue
                for d in N4:
                    n = (c[0] + d[0], c[1] + d[1])
                    if n not in nonwall:
                        continue
                    isg = n in glass
                    if isg and not gl:
                        continue
                    if n in burning and not fire:
                        continue
                    nt = tk + tw
                    nh = hp + (dmg if isg else 0) + (hloss * tw if burn_at(n, t0 + nt) else 0)
                    nc = nt + lw * nh
                    if n not in dist or nc < dist[n][0]:
                        dist[n] = (nc, nt, nh)
                        heapq.heappush(heap, (nc, nt, nh, n))
            return dist

        def best_safe(dist):
            b = None
            for c, (cst, tk, hp) in dist.items():
                if c[1] >= safe_from and c not in burning:
                    if b is None or cst < b[0]:
                        b = (cst, tk, hp, c)
            return b

        m0 = dij([robot], 0, False, False, lam)
        m1 = dij([robot], 0, False, True, lam)
        m2 = dij([robot], 0, True, True, lam)
        home_est = {}
        for name, m in (("free", m0), ("glass", m1), ("fire", m2)):
            b = best_safe(m)
            if b is not None:
                home_est[name] = (b[1] + drop_t, b[2], b[3])
        h = obs.get("home") or {}
        if h.get("ticks") is not None:
            th_now = h["ticks"]
            hp_home = home_est.get("free", (0, 0))[1]
        elif home_est:
            bb = min(home_est.values(), key=lambda x: x[0] + 3.0 * x[1])
            th_now, hp_home = bb[0], bb[1]
        else:
            th_now, hp_home = BIG, BIG

        ret_cache = {}

        def ret_leg(r, t1):
            kk = (r, int(t1 // 8))
            if kk not in ret_cache:
                ret_cache[kk] = best_safe(dij([r], t1, True, True, 3.0))
            return ret_cache[kk]

        # ---- evaluate items
        floor_left = []
        best = None
        for it in obs.get("items") or []:
            if it.get("where") != "floor":
                continue
            if it.get("kind") not in (None, "item"):
                continue
            v = it.get("value", 0) or 0
            if v <= 0.05:
                continue
            floor_left.append(it)
            k = it["id"]
            c = tuple(it["cell"])
            R = [(c[0] + a, c[1] + b) for a, b in N8]
            R = [r for r in R if r in nonwall]
            options = []
            if it.get("ticks_to_get") is not None:
                options.append((("get", k), m0, it["ticks_to_get"], False))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                options.append((("get", k, "glass"), m1, og["cells_away"] * tw + pick_t, False))
            if not options:
                options.append((("get", k, True, "glass"), m2, None, True))
            burning_item = bool(it.get("burning"))
            start = it.get("start", v) or v
            for cmd, m, t_obs, firey in options:
                if self._failed(cmd, tick):
                    continue
                rs = [(m[r], r) for r in R if r in m]
                if not rs:
                    continue
                (cst, tk, hp), r = min(rs, key=lambda x: (x[0][0], x[1]))
                t1 = t_obs if t_obs is not None else tk + pick_t
                hp1 = hp + (hloss * pick_t if burn_at(r, t1) else 0)
                b = ret_leg(r, t1)
                if b is None:
                    continue
                t2 = b[1] + drop_t + tw
                hp2 = b[2]
                if t1 + t2 + 8 > rem:
                    continue
                margin = 15 + (10 if firey else 0)
                if health - hp1 - hp2 < margin:
                    continue
                if burning_item:
                    v_at = v - loss * start * t1
                else:
                    f = fd.get(c, BIG)
                    lt = t1 - f * ptpc if f < BIG else -1
                    v_at = v - (loss * start * lt if lt > 0 else 0.0)
                if v_at <= 0.05:
                    continue
                r_cells = fd.get(c, BIG)
                if far(c):
                    r_cells = min(r_cells, fd_door)
                urg = 1.0 + 1.5 * math.exp(-min(r_cells, 50) / 4.0)
                if far(c):
                    urg *= 1.5
                pri = v_at * urg / (t1 + lam * hp1 + 12.0)
                if best is None or pri > best["pri"]:
                    best = {"pri": pri, "cmd": cmd, "t1": t1, "t2": t2, "v": v_at,
                            "cell": c, "glass": len(cmd) > 2, "hp": hp1 + hp2}

        # ---- with a bag: protect it
        if bag:
            if th_now + 10 >= rem:
                return self._home_cmd(obs, tick, home_est)
            if hp_home + 20 >= health:
                return self._home_cmd(obs, tick, home_est)
            if best is None:
                return self._home_cmd(obs, tick, home_est)
            if best["t1"] + best["t2"] > 0.6 * rem and bag_value > best["v"]:
                return self._home_cmd(obs, tick, home_est)
            if (not far(robot)) and far(best["cell"]) and bag_value >= 2 \
                    and h.get("ticks") is not None and h["ticks"] <= 30:
                return self._home_cmd(obs, tick, home_est)

        # ---- early doorway sweep: opens fire-free, glass-free routes both ways
        door_glass = [c for c in D if c in glass and c not in burning]
        door_clean = [c for c in D if c not in glass and c not in burning]
        if (not bag) and door_glass and not door_clean and not self.door_swept \
                and tick < 80 and not far(robot):
            far_val = sum((it.get("value") or 0) for it in floor_left if far(tuple(it["cell"])))
            if far_val >= 0.25 * total_value and fd_door * tpc > 80:
                cand = [c for c in door_glass if not self._failed(("clear", c), tick)]
                if cand:
                    tgt = min(cand, key=lambda c: abs(c[0] - robot[0]) + abs(c[1] - robot[1]))
                    if abs(tgt[0] - robot[0]) + abs(tgt[1] - robot[1]) <= 5:
                        self.door_swept = True
                        return ("clear", (tgt[0], tgt[1]))

        if best is None:
            if bag:
                return self._home_cmd(obs, tick, home_est)
            if not floor_left:
                return None
            if in_safe:
                return ("wait", 20)
            # go to the safe strip and wait there
            for m, extra in ((m0, ()), (m1, ("glass",)), (m2, (True, "glass"))):
                cands = [(v[0], c) for c, v in m.items()
                         if c[1] >= safe_from and c in open_set and c not in burning]
                if cands:
                    tgt = min(cands)[1]
                    cmd = ("go", (tgt[0], tgt[1])) + extra
                    if not self._failed(cmd, tick):
                        return cmd
            return ("wait", 10)

        # ---- sweep the doorway glass when crossing over it
        if best["glass"] and D and far(robot) != far(best["cell"]) and not door_clean:
            dg = [c for c in door_glass if not self._failed(("clear", c), tick)]
            if dg:
                tgt = min(dg, key=lambda c: abs(c[0] - robot[0]) + abs(c[1] - robot[1]))
                dist = abs(tgt[0] - robot[0]) + abs(tgt[1] - robot[1])
                safe_door = fd_door >= BIG or fd_door * ptpc > dist * tw + 30
                if safe_door and (dist <= 3 or (health < 50 and dist <= 8)):
                    self.door_swept = True
                    return ("clear", (tgt[0], tgt[1]))

        return best["cmd"]
```