The recorded games and the last program's scores show four problems:
- **Deaths in rooms 113 and 115.** Both came from "get … True glass" trips into the far half. The fire then closed the way back. "home True" failed because the doorway glass blocks any fire-only route, and "home True glass" killed the robot.
- **Glass damage was undercounted.** The old check counted distinct glass cells, but a round trip steps on the same doorway glass twice.
- **A route home was guessed.** Items with no known way home were still fetched on a rough estimate. This program skips them.
- **Room 114 fell below the reflex.** A late fire crossing ("get 6 True") cost 60 health, and the episode probably ended before that bag was banked.

What this program changes:
1. Every route is checked for whether it crosses the partition (row 5). Crossings need extra time before the fire is predicted to reach the route, both on solo trips and when adding items to a batch.
2. Health cost counts every glass step and every fire cell (8 health each).
3. Fire crossings as a last resort need health of at least 60, at most 3 fire cells and 1 glass step, and good time to spare.
4. When the bag is trapped behind doorway glass, the program sweeps the glass if the fire is still far from it. Otherwise it steps over the glass. Fire routes come last, with the fire-and-glass form tried first.
5. Clearing the doorway is still preferred for south items, as it worked in rooms 112 and 117. The rest of the time-aware batching is kept.

```python
"""Glass-task program, round 2: time-aware batching, doorway sweeping, stricter risk control."""

import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
INF = float("inf")
BIG = 1e9
PART_ROW = 5


def _norm(c):
    if isinstance(c, (list, tuple)):
        return tuple(_norm(x) for x in c)
    return c


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.walk = costs.get("ticks_per_cell", 4) or 4
        self.pick_t = costs.get("pick_ticks", 10) or 10
        self.drop_t = costs.get("drop_ticks", 5) or 5
        self.loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.fire_hp = float(costs.get("health_loss_per_tick", 2.0) or 2.0) * self.walk
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
        self.fail_tick = {}
        self.fail_count = {}
        self.hist = []
        self.prev_burn = None
        self.prev_tick = None
        self.fire_tpc = 10.0

    # ------------------------------------------------------------ bookkeeping
    def _note_failure(self, obs, t):
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and isinstance(res, dict) and not res.get("done"):
            k = _norm(last)
            self.fail_tick[k] = t
            self.fail_count[k] = self.fail_count.get(k, 0) + 1

    def _bad(self, cmd, t):
        k = _norm(cmd)
        if self.fail_tick.get(k) == t:
            return True
        if k and k[0] in ("get", "clear") and self.fail_count.get(k, 0) >= 2:
            return True
        return False

    def _first_ok(self, cmds, t):
        for c in cmds:
            if c is not None and not self._bad(c, t):
                return c
        return None

    def decide(self, obs):
        t = obs.get("tick", 0) if isinstance(obs, dict) else 0
        try:
            self._note_failure(obs, t)
        except Exception:
            pass
        try:
            return self._decide(obs, t)
        except Exception:
            try:
                return self._fallback(obs, t)
            except Exception:
                return None

    def _fallback(self, obs, t):
        if obs.get("bag"):
            c = self._first_ok([("home",), ("home", "glass"), ("home", True, "glass"), ("home", True)], t)
            return c if c is not None else ("wait", 5)
        best = None
        for it in obs.get("items", []):
            if it.get("where") == "floor" and (it.get("value") or 0) > 0 and it.get("ticks_to_get") is not None:
                c = ("get", it["id"])
                if not self._bad(c, t) and (best is None or it["value"] > best[0]):
                    best = (it["value"], c)
        return best[1] if best else None

    # ------------------------------------------------------------ geometry
    @staticmethod
    def _search(sources, passable, fire, glass, allow_fire, allow_glass):
        dist, par, h = {}, {}, []
        for s in sources:
            if s not in dist:
                dist[s] = 0
                par[s] = None
                h.append((0, s))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            for dx, dy in N4:
                nb = (c[0] + dx, c[1] + dy)
                if nb not in passable:
                    continue
                w = 1
                if nb in fire:
                    if not allow_fire:
                        continue
                    w += 40
                if nb in glass:
                    if not allow_glass:
                        continue
                    w += 60
                nd = d + w
                if nd < dist.get(nb, INF):
                    dist[nb] = nd
                    par[nb] = c
                    heapq.heappush(h, (nd, nb))
        return dist, par

    @staticmethod
    def _bfs8(src, cells):
        d = {c: 0 for c in src}
        q = deque(src)
        while q:
            c = q.popleft()
            for dx, dy in N8:
                nb = (c[0] + dx, c[1] + dy)
                if nb in cells and nb not in d:
                    d[nb] = d[c] + 1
                    q.append(nb)
        return d

    @staticmethod
    def _back(par, s, limit=1000):
        p, c, n = [], s, 0
        while c is not None and n < limit:
            p.append(c)
            c = par.get(c)
            n += 1
        return p  # s ... source

    # ------------------------------------------------------------ main
    def _decide(self, obs, t):
        g = obs["grid"]
        walls = set(tuple(c) for c in g.get("walls") or [])
        open_ = set(tuple(c) for c in g.get("open") or [])
        fire = set(tuple(c) for c in g.get("burning") or [])
        safe_from = g.get("safe_rows_from", 11)
        gi = obs.get("glass") or {}
        glass = set()
        for c in gi.get("cells") or []:
            if isinstance(c, (list, tuple)) and len(c) == 2:
                glass.add(tuple(c))
        sw = gi.get("swept")
        if isinstance(sw, (list, tuple)):
            for c in sw:
                if isinstance(c, (list, tuple)) and len(c) == 2:
                    glass.discard(tuple(c))
        damage = float(gi.get("damage", 15) or 0)
        sweep_t = gi.get("sweep_ticks", 6) or 6
        passable = (open_ | glass | fire) - walls
        robot = obs["robot"]
        rc = tuple(robot["cell"])
        passable.add(rc)
        health = obs.get("health", 100) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or self.end_share
        total = obs.get("total_value", 1.0) or 1.0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        fire_hp = self.fire_hp

        # --- fire spread speed (ticks per cell)
        fireable = passable | fire
        if self.prev_burn is None:
            self.prev_burn, self.prev_tick = set(fire), t
        elif t - self.prev_tick >= 20:
            new = fire - self.prev_burn
            if new and self.prev_burn:
                dm = self._bfs8(self.prev_burn, fireable)
                md = max(dm.get(c, 1) for c in new)
                if md > 0:
                    est = (t - self.prev_tick) / float(md)
                    self.fire_tpc = min(25.0, max(4.0, 0.6 * self.fire_tpc + 0.4 * est))
            self.prev_burn, self.prev_tick = set(fire), t
        fd = self._bfs8(fire, fireable) if fire else {}
        tpc = self.fire_tpc

        def arr(c):
            d = fd.get(c)
            return BIG if d is None else d * tpc

        # --- time until the episode likely ends
        self.hist.append((t, share))
        ref = self.hist[0]
        for h in self.hist:
            if h[0] <= t - 30:
                ref = h
        rem = ticks_left
        if t > ref[0]:
            rate = (share - ref[1]) / float(t - ref[0])
            if rate > 1e-5:
                rem = min(rem, (end_share - share) / (rate * 1.5))
        rem = max(0.0, rem)

        # --- searches
        safe_cells = [c for c in passable if c[1] >= safe_from]
        safe_cool = [c for c in safe_cells if c not in fire]
        R0 = self._search([rc], passable, fire, glass, False, False)
        RG = self._search([rc], passable, fire, glass, False, True)
        RF = self._search([rc], passable, fire, glass, True, True)
        H0 = self._search(safe_cool, passable, fire, glass, False, False)
        HG = self._search(safe_cool, passable, fire, glass, False, True)
        HF = self._search(safe_cells, passable, fire, glass, True, True)

        walk, pick_t, drop_t = self.walk, self.pick_t, self.drop_t

        def ev(it, R, H, api_t):
            cx, cy = it["cell"]
            reach = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    c = (cx + dx, cy + dy)
                    if c in passable and c in R[0]:
                        reach.append(c)
            if not reach:
                return None
            s = min(reach, key=lambda c: (R[0][c] + H[0].get(c, INF), R[0][c]))
            if s not in H[0]:
                return None
            p1 = list(reversed(self._back(R[1], s)))
            p2 = self._back(H[1], s)
            tg = api_t if api_t is not None else walk * (len(p1) - 1) + pick_t
            th = walk * (len(p2) - 1) + drop_t
            slack = BIG
            for i, c in enumerate(p1[1:], 1):
                slack = min(slack, arr(c) - walk * i)
            for j, c in enumerate(p2[1:], 1):
                slack = min(slack, arr(c) - (tg + walk * j))
            route = p1[1:] + p2[1:]
            gl = []
            for c in route:
                if c in glass and c not in gl:
                    gl.append(c)
            gsteps = sum(1 for c in route if c in glass)
            nf = sum(1 for c in route if c in fire)
            cross = any(c[1] == PART_ROW for c in route)
            return {"t_get": tg, "t_home": th, "slack": slack, "glass": gl, "gsteps": gsteps,
                    "fire": nf, "cross": cross}

        def vpick(it, tg):
            v = it.get("value", 0.0) or 0.0
            st = it.get("start", v) or v
            if it.get("burning"):
                v -= self.loss * st * tg
            else:
                a = arr(tuple(it["cell"]))
                if a < tg:
                    v -= self.loss * st * (tg - a)
            return max(0.0, v)

        floor = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05]

        # ============================== carrying something
        if bag:
            if rc[1] >= safe_from:
                c = self._first_ok([("home",), ("drop",)], t)
                return c if c is not None else ("wait", 2)
            home = obs.get("home") or {}
            ht = home.get("ticks") if isinstance(home, dict) else None
            if ht is not None:
                best = None
                if health >= 25 and not robot.get("in_fire"):
                    for it in floor:
                        api_t = it.get("ticks_to_get")
                        if api_t is None:
                            continue
                        e = ev(it, R0, H0, api_t)
                        if not e:
                            continue
                        trip = e["t_get"] + e["t_home"]
                        extra = trip - ht
                        if trip + 10 > rem:
                            continue
                        if extra > min(2 * e["t_home"] + 10, 90):
                            continue
                        need = 12 + 0.25 * trip + 40.0 * bag_value / total
                        if e["cross"]:
                            need += 15
                        if e["slack"] < need:
                            continue
                        v = vpick(it, e["t_get"])
                        if v < 0.3:
                            continue
                        sc = v / max(extra, 4)
                        cmd = ("get", it["id"])
                        if not self._bad(cmd, t) and (best is None or sc > best[0]):
                            best = (sc, cmd)
                cmds = ([best[1]] if best else []) + [("home",), ("home", "glass"),
                                                       ("home", True, "glass"), ("home", True)]
                c = self._first_ok(cmds, t)
                return c if c is not None else ("wait", 5)
            # no clean route home
            hog = gi.get("home_over_glass")
            cmds = []
            if hog is not None and rc in HG[0]:
                pieces = 1
                if isinstance(hog, dict):
                    pieces = hog.get("pieces", 1) or 1
                g0, steps_to = None, 0
                path = self._back(HG[1], rc)
                for n, c in enumerate(path[1:], 1):
                    if c in glass:
                        g0, steps_to = c, n
                        break
                sweep_safe = False
                if g0 is not None:
                    tclear = walk * max(0, steps_to - 1) + sweep_t
                    tback = tclear + walk * len(path) + drop_t
                    if arr(g0) > tclear + 30 and tback + 10 < rem and pieces <= 2:
                        sweep_safe = True
                if g0 is not None and sweep_safe:
                    cmds += [("clear", g0), ("home", "glass")]
                elif health > damage * pieces + 10:
                    cmds.append(("home", "glass"))
                    if g0 is not None:
                        cmds.append(("clear", g0))
                else:
                    if g0 is not None:
                        cmds.append(("clear", g0))
                    cmds.append(("home", "glass"))
            elif hog is not None:
                cmds.append(("home", "glass"))
            cmds += [("home", True, "glass"), ("home", True)]
            c = self._first_ok(cmds, t)
            return c if c is not None else ("wait", 5)

        # ============================== empty bag
        opts = []
        time_blocked = False
        for it in floor:
            iid = it["id"]
            api_t = it.get("ticks_to_get")
            if api_t is not None:
                e = ev(it, R0, H0, api_t)
                hc = 0.0
                if e is None:
                    e = ev(it, R0, HG, api_t)
                    if e:
                        hc = damage * e["gsteps"]
                if e is None:
                    continue
                trip = e["t_get"] + e["t_home"]
                if trip + 10 > rem:
                    time_blocked = True
                    continue
                need = 4 + 0.12 * trip + (15 if e["cross"] else 0)
                if e["slack"] < need or health - hc < 30:
                    continue
                v = vpick(it, e["t_get"])
                if v > 0.05:
                    opts.append((v / max(trip, 1), [("get", iid)]))
                continue
            # needs glass
            e = ev(it, RG, HG, None)
            if e is not None:
                trip = e["t_get"] + e["t_home"]
                gl = e["glass"]
                v = vpick(it, e["t_get"])
                if v <= 0.05:
                    continue
                cross_need = 15 if e["cross"] else 0
                if gl:
                    n = len(gl)
                    extra = n * (sweep_t + 8)
                    step_ok = health - e["gsteps"] * damage >= 35
                    if trip + extra + 10 <= rem and e["slack"] >= 0.12 * trip + extra + cross_need:
                        cl = [("clear", gl[0])]
                        if step_ok:
                            cl.append(("get", iid, "glass"))
                        opts.append((v / (trip + extra), cl))
                    elif trip + 10 <= rem and step_ok and e["slack"] >= 0.15 * trip + cross_need:
                        opts.append((0.85 * v / trip, [("get", iid, "glass")]))
                    else:
                        time_blocked = True
                else:
                    og = it.get("over_glass")
                    if og is not None and trip + 25 <= rem and health >= 50 \
                            and e["slack"] >= 0.15 * trip + cross_need:
                        rc_south = rc[1] < PART_ROW
                        it_south = it["cell"][1] < PART_ROW
                        door = sorted([c for c in glass if c[1] == PART_ROW],
                                      key=lambda c: abs(c[0] - rc[0]) + abs(c[1] - rc[1]))
                        cl = []
                        if rc_south != it_south and door:
                            cl.append(("clear", door[0]))
                        cl.append(("get", iid, "glass"))
                        opts.append((0.8 * v / (trip + 12), cl))
                continue

        if not opts and health >= 60:
            # last resort: a short fire crossing for a worthwhile item
            for it in floor:
                if it.get("burning"):
                    continue
                e = ev(it, RF, HF, None)
                if e is None:
                    continue
                if e["fire"] > 3 or e["gsteps"] > 1:
                    continue
                trip = e["t_get"] + e["t_home"]
                hc = fire_hp * e["fire"] + damage * e["gsteps"] + 10
                v = vpick(it, e["t_get"])
                if v < 1.5 or trip + 30 > rem or health - hc < 50:
                    continue
                cmd = ("get", it["id"], True, "glass") if e["gsteps"] else ("get", it["id"], True)
                opts.append((v / trip, [cmd]))

        opts.sort(key=lambda o: -o[0])
        for sc, cmds in opts:
            c = self._first_ok(cmds, t)
            if c is not None:
                return c

        if robot.get("in_fire") or (rc[1] < safe_from and rc not in H0[0]):
            cands = [c for c in RF[0] if c not in fire and c[1] >= safe_from]
            if not cands:
                cands = [c for c in RF[0] if c not in fire]
            if cands:
                tgt = min(cands, key=lambda c: (RF[0][c], 0 if c[1] >= safe_from else 1))
                if tgt != rc:
                    c = self._first_ok([("go", tgt, True), ("go", tgt, True, "glass")], t)
                    if c is not None:
                        return c
        if floor and time_blocked and ticks_left > 10:
            return ("wait", 10)
        return None
```