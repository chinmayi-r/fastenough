The recorded games and validation runs point to six changes:

- The planner fills the bag with many items, banks once at the end, and crosses fire only when nothing else can be reached. Round 1 copied that and beat the reflex in 6 of 10 rooms.
- Rooms 110 and 119: "go" steps were illegal (6,4 and 9,4). The path search treated burning furniture as floor. Paths now use only cells that were ever listed in `open`. If the next step is not open now, the program falls back to `("get", k, True)` or `("home", True)`.
- Rooms 113 and 118: it went home too early, and the margin against fire arriving grew too fast with the bag's value. I lowered that margin (scale 40 → 28) and made the end-of-episode estimate from the burn rate less pessimistic (0.8 → 0.88). The bag-loss check before each extra item stays.
- Room 113 waited with items left that it could not reach. Fire crossings are now allowed at a slightly lower health floor, and the crossing check uses a looser time limit.
- With nothing of value left on the floor and an empty bag, it stops instead of waiting in a strip that may burn. If it is standing in fire, it first steps out.
- Everything else is kept: the fire-arrival map, value-per-tick choices with urgency, the alarm door deadline, people and glass handling, and the fallback on any exception.

```python
import math
import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        costs = rules.get("costs") or {}
        self.step = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.end_share = float(rules.get("end_share", 0.5) or 0.5)
        self.skip = {}
        self.hist = []
        self.fire0 = None
        self.target = None
        self.fails = 0
        self.slow = 1.0
        self.help_t = self.pick_t
        self.end_t = INF
        self.end_t_loose = INF
        self.ft = {}
        self.burning = set()
        self.walk = set()
        self.walk_pen = set()
        self.open_all = set()
        self.open_now = set()
        self.safe_from = 11
        self.S = 12.0
        self.tick = 0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                return ("wait", 5)

    def _fallback(self, obs):
        if obs.get("bag"):
            h = obs.get("home") or {}
            return ("home",) if h.get("ticks") is not None else ("home", True)
        todo = [i for i in obs.get("items", [])
                if i.get("where") == "floor" and (i.get("value") or 0) > 0
                and i.get("ticks_to_get") is not None and i.get("kind") != "person"]
        if todo:
            best = max(todo, key=lambda i: i["value"] / (i["ticks_to_get"] + 10.0))
            return ("get", best["id"])
        if (obs.get("ticks_left") or 0) > 15:
            return ("wait", 10)
        return None

    # ------------------------------------------------------------------ world model
    def _setup(self, obs):
        tick = obs["tick"]
        self.tick = tick
        g = obs["grid"]
        nx, ny = g["nx"], g["ny"]
        self.safe_from = g.get("safe_rows_from", 11)
        walls = set(tuple(c) for c in (g.get("walls") or []))
        self.burning = set(tuple(c) for c in (g.get("burning") or []))
        openc = set(tuple(c) for c in (g.get("open") or []))
        self.open_now = openc
        self.open_all |= openc
        glass = set()
        gl = obs.get("glass")
        if gl:
            glass = set(tuple(c) for c in (gl.get("cells") or []))
        self.walk = (openc - glass) - self.burning
        self.walk_pen = self.open_all - glass - walls
        wet = set()
        fl = obs.get("flood")
        if fl:
            wet = set(tuple(c) for c in (fl.get("wet") or []))

        n = len(self.burning)
        if n and self.fire0 is None:
            self.fire0 = tick
        S = 12.0
        if n >= 4 and self.fire0 is not None:
            el = tick - self.fire0 + 10.0
            r = max(0.7, math.sqrt(n / 2.0))
            S = min(18.0, max(8.0, 0.8 * el / r))
        self.S = S

        dist = {}
        q = deque()
        for c in self.burning:
            dist[c] = 0
            q.append(c)
        while q:
            c = q.popleft()
            d = dist[c] + 1
            for di, dj in N4:
                m = (c[0] + di, c[1] + dj)
                if m in dist or not (0 <= m[0] < nx and 0 <= m[1] < ny):
                    continue
                if m in walls or m in wet:
                    continue
                dist[m] = d
                q.append(m)
        ft = {}
        for c, d in dist.items():
            ft[c] = -INF if d == 0 else tick + S * (d - 0.5)
        self.ft = ft

        end_t = tick + float(obs.get("ticks_left") or 0)
        al = obs.get("alarm")
        if al:
            doors = [tuple(c) for c in (al.get("door_cells") or [])]
            warn = al.get("warning") or 0
            if al.get("passed") or al.get("door_open") is False:
                close = -INF
                low = -INF
            elif al.get("on") and al.get("deadline") is not None:
                close = low = float(al["deadline"])
            else:
                e = al.get("earliest") or 0
                l = al.get("latest") or e
                low = max(tick + warn, e)
                close = max(tick + warn, (e + l) / 2.0)
            for c in doors:
                self.ft[c] = min(self.ft.get(c, INF), close)
            if al.get("effect") == "end" and low > -INF:
                end_t = min(end_t, low)

        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        old = None
        for t, s in self.hist:
            if tick - t >= 40:
                old = (t, s)
        loose = end_t
        if old is not None and tick > old[0]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 1e-6:
                left = (self.end_share - share) / rate
                end_t = min(end_t, tick + 0.88 * left)
                loose = min(loose, tick + 0.97 * left)
        self.end_t = end_t
        self.end_t_loose = loose

    def tbfs(self, start, t0, margin, step):
        arr = {start: t0}
        q = deque([start])
        ft = self.ft
        while q:
            c = q.popleft()
            a = arr[c] + step
            for di, dj in N4:
                m = (c[0] + di, c[1] + dj)
                if m in arr or m not in self.walk:
                    continue
                if a + margin >= ft.get(m, INF):
                    continue
                arr[m] = a
                q.append(m)
        return arr

    def home_time(self, start, t0, margin, step):
        if start[1] >= self.safe_from:
            return t0
        arr = {start: t0}
        q = deque([start])
        ft = self.ft
        while q:
            c = q.popleft()
            a = arr[c] + step
            for di, dj in N4:
                m = (c[0] + di, c[1] + dj)
                if m in arr or m not in self.walk:
                    continue
                if a + margin >= ft.get(m, INF):
                    continue
                if m[1] >= self.safe_from:
                    return a
                arr[m] = a
                q.append(m)
        return None

    def best_stand(self, arr, cell):
        best, ba = None, INF
        for di, dj in N8:
            c = (cell[0] + di, cell[1] + dj)
            a = arr.get(c)
            if a is not None and a < ba:
                best, ba = c, a
        return best, ba

    def value_at(self, it, tp, tick):
        v = float(it.get("value") or 0.0)
        st = float(it.get("start") or v)
        rate = self.iloss * st
        cell = tuple(it["cell"])
        if it.get("burning"):
            v -= rate * max(0.0, tp - tick)
        else:
            f = self.ft.get(cell, INF)
            if f < tp:
                v -= rate * (tp - max(f, tick))
        return max(0.0, v)

    def pen_path(self, start, goal):
        burning = self.burning
        soon = self.tick + 2 * self.S
        dist = {start: 0.0}
        nb = {start: 0}
        prev = {}
        heap = [(0.0, 0, start)]
        cnt = 0
        while heap:
            d, _, c = heapq.heappop(heap)
            if d > dist.get(c, INF):
                continue
            if goal(c):
                path = [c]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                path.reverse()
                return path, nb[c]
            for di, dj in N4:
                m = (c[0] + di, c[1] + dj)
                if m not in self.walk_pen:
                    continue
                w = 1.0
                b = 0
                if m in burning:
                    w += 30.0
                    b = 1
                elif self.ft.get(m, INF) < soon:
                    w += 4.0
                nd = d + w
                if nd < dist.get(m, INF):
                    dist[m] = nd
                    nb[m] = nb[c] + b
                    prev[m] = c
                    cnt += 1
                    heapq.heappush(heap, (nd, cnt, m))
        return None, 0

    # ------------------------------------------------------------------ choices
    def evaluate(self, robot, tick, bagv, total, items, bag_empty, m_base, m_scale):
        m0 = m_base + m_scale * bagv / total
        arr = self.tbfs(robot, tick, m0, self.step)
        out = []
        for it in items:
            person = it.get("kind") == "person"
            if person and not bag_empty:
                continue
            cell = tuple(it["cell"])
            st, a = self.best_stand(arr, cell)
            if st is None:
                continue
            tp = a + (self.help_t if person else self.pick_t)
            vnew = self.value_at(it, tp, tick)
            if vnew <= 1e-6:
                continue
            m1 = m_base + m_scale * (bagv + vnew) / total
            stepb = self.step * (self.slow if person else 1.0)
            hb = self.home_time(st, tp, m1, stepb)
            if hb is None:
                continue
            fin = hb + self.drop_t
            if fin > self.end_t - 2:
                continue
            f = self.ft.get(cell, INF)
            fr = 0.0 if it.get("burning") else min(f - tick, 1e9)
            urg = 1.0 + 1.5 * max(0.0, 1.0 - fr / 150.0) + 0.6 * min(1.0, (fin - tp) / 80.0)
            score = vnew / (tp - tick + 8.0) * urg
            out.append((score, -a, -it["id"], it["id"]))
        return out

    def go_home(self, obs, robot, person=False):
        last, res = obs.get("last_command"), obs.get("last_result")
        if robot[1] >= self.safe_from:
            return ("home", True) if person else ("drop",)
        h = obs.get("home") or {}
        if h.get("ticks") is not None:
            return ("home",)
        if last and last[0] == "go" and res is not None and not res.get("done"):
            return ("home", True)
        if person:
            return ("home", True)
        p, n = self.pen_path(robot, lambda c: c[1] >= self.safe_from)
        if p is None or len(p) < 2:
            return ("home", True)
        if p[1] not in self.open_now:
            return ("home", True)
        return ("go", p[1], True)

    def continue_cross(self, obs, robot, items, health):
        k = self.target
        it = None
        for i in items:
            if i["id"] == k:
                it = i
                break
        if it is None:
            self.target = None
            return None
        cell = tuple(it["cell"])
        person = it.get("kind") == "person"
        if cheb(robot, cell) <= 1:
            return ("get", k) if person else ("pick", k)
        if it.get("ticks_to_get") is not None:
            return ("get", k)
        last, res = obs.get("last_command"), obs.get("last_result")
        if last and last[0] == "go" and res is not None and not res.get("done"):
            return ("get", k, True)
        p, n = self.pen_path(robot, lambda c: cheb(c, cell) <= 1)
        if p is None or len(p) < 2:
            self.target = None
            return None
        if health - 1.6 * self.step * self.hloss * n < 6:
            self.target = None
            return None
        if p[1] not in self.open_now:
            return ("get", k, True)
        return ("go", p[1], True)

    def plan_cross(self, obs, robot, items, health, tick):
        best = None
        for it in items:
            cell = tuple(it["cell"])
            p1, n1 = self.pen_path(robot, lambda c, cell=cell: cheb(c, cell) <= 1)
            if p1 is None:
                continue
            st = p1[-1]
            p2, n2 = self.pen_path(st, lambda c: c[1] >= self.safe_from)
            if p2 is None:
                continue
            if n1 + n2 == 0:
                continue
            est = 1.6 * self.step * self.hloss * (n1 + n2) + 6.0
            if health - est < 10:
                continue
            t = (len(p1) - 1 + len(p2) - 1) * self.step + self.pick_t + self.drop_t
            if tick + t > self.end_t_loose:
                continue
            tp = tick + (len(p1) - 1) * self.step + self.pick_t
            v = self.value_at(it, tp, tick)
            if v <= 1e-6:
                continue
            sc = v / (t + 10.0 * (n1 + n2))
            if best is None or sc > best[0]:
                best = (sc, it["id"])
        if best is None:
            return None
        self.target = best[1]
        return self.continue_cross(obs, robot, items, health)

    def escape_fire(self, robot, tick):
        p, n = self.pen_path(robot, lambda c: c not in self.burning
                             and self.ft.get(c, INF) > tick + 20)
        if p is not None and len(p) >= 2 and p[1] in self.open_now:
            return ("go", p[1], True)
        return None

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            if last[0] in ("get", "pick") and len(last) > 1:
                self.skip[last[1]] = tick + 25
            if (res.get("ticks") or 0) == 0:
                self.fails += 1
            else:
                self.fails = 0
        else:
            self.fails = 0
        if self.fails >= 3:
            self.fails = 0
            return ("wait", 5)

        self._setup(obs)
        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bagv = float(obs.get("bag_value") or 0.0)
        total = float(obs.get("total_value") or self.rules.get("total_value") or 1.0) or 1.0
        health = float(obs.get("health") or 0.0)
        ppl = obs.get("people") or {}
        self.slow = float(ppl.get("slow") or 1.0)
        self.help_t = float(ppl.get("help_up_ticks") or self.pick_t)

        all_floor = [it for it in (obs.get("items") or [])
                     if it.get("where") == "floor" and (it.get("value") or 0) > 1e-9]
        items = [it for it in all_floor if self.skip.get(it["id"], -1) < tick]

        if ppl.get("with_robot"):
            self.target = None
            return self.go_home(obs, robot, person=True)

        if bag:
            self.target = None
            cands = self.evaluate(robot, tick, bagv, total, items, False, 6.0, 28.0)
            if cands:
                return ("get", max(cands)[3])
            h = obs.get("home") or {}
            if (h.get("ticks") is None and robot[1] < self.safe_from
                    and not obs["robot"].get("in_fire")):
                p, n = self.pen_path(robot, lambda c: c[1] >= self.safe_from)
                if p is not None:
                    est = 1.6 * self.step * self.hloss * n
                    for it in items:
                        if it.get("kind") == "person":
                            continue
                        if cheb(robot, tuple(it["cell"])) <= 1 and health - est > 40:
                            return ("pick", it["id"])
            return self.go_home(obs, robot)

        # empty bag
        if not all_floor:
            if obs["robot"].get("in_fire"):
                r = self.escape_fire(robot, tick)
                if r is not None:
                    return r
            return None

        if self.target is not None:
            r = self.continue_cross(obs, robot, items, health)
            if r is not None:
                return r

        cands = self.evaluate(robot, tick, 0.0, total, items, True, 6.0, 28.0)
        if not cands:
            cands = self.evaluate(robot, tick, 0.0, total, items, True, 0.0, 0.0)
        if cands:
            return ("get", max(cands)[3])

        reach = []
        for it in items:
            ttg = it.get("ticks_to_get")
            if ttg is None or tick + ttg >= self.end_t:
                continue
            v = self.value_at(it, tick + ttg, tick)
            if v > 1e-6:
                reach.append((v / (ttg + 8.0), -it["id"], it["id"]))
        if reach:
            return ("get", max(reach)[2])

        r = self.plan_cross(obs, robot, items, health, tick)
        if r is not None:
            return r

        if obs["robot"].get("in_fire"):
            r = self.escape_fire(robot, tick)
            if r is not None:
                return r
        if items and (obs.get("ticks_left") or 0) > 15:
            return ("wait", 10)
        if obs["robot"].get("in_fire") and (obs.get("ticks_left") or 0) > 2:
            return ("wait", 1)
        return None
```