The recorded games show these problems:
- **Deaths from fetching the person first.** In 6 of 10 validation rooms the old program fetched the person first. The way home then closed while it walked at half speed ("home [no route]"), and it died in the fire. Rooms 113, 114, 115 and 119 scored 0.
- **What the planner did instead.** It fetched the person first only when the fire was far from the way back (rooms 101, 104). Otherwise it gathered several items per trip, banked, and went for the person at the end.
- **The late person rescue is a free bet.** It cost nothing when the bag was empty (rooms 103, 105, 106).
- **Repeated refused commands.** The planner lost long stretches asking for an item while carrying the person, or a person while carrying items. Both are refused.

What the new program does differently:
- **Fire forecast.** It estimates how fast the fire front moves from how the burning area grows. From that it guesses when the fire reaches each cell.
- **Safety check on every trip.** A fetch is allowed only if the robot can reach the item and then get home before the fire arrives on every cell of the way. Trips with the person are checked at half speed, including the 20 ticks to help them up.
- **Safe trips first.** If the person can be rescued safely, it goes for them first. Otherwise it fetches safe items, several per trip, and goes home when no safe, worthwhile item remains.
- **Free bets only with an empty bag.** When nothing safe is left, it tries the most valuable thing still reachable. Through fire, it goes only if the expected health cost of the walk in and out fits its health.
- **Avoids refused commands.** It never asks for an item while the person is with it, or for the person while the bag holds items.

```python
"""People task: fire-aware trips. Person first only if a forecast says the slow way home stays open;
items in multi-pick trips whose way home stays open; free bets (bag empty) only when nothing safe is left."""

import heapq
import math
from collections import deque

D4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
D8 = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
INF = 1e9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.skip_fire = set()
        self.bad = set()
        self.hist = []  # (tick, n_burning, share)

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return None

    # ---------- estimates ----------
    def _speed(self, tick, n):
        """Ticks for the fire front to advance one cell."""
        rr = lambda k: math.sqrt(max(k, 1) / 3.0)
        old = None
        for t, k, _ in self.hist:
            if 25 <= tick - t <= 100:
                old = (t, k)
                break
        if old is None:
            return 25.0
        dr = rr(n) - rr(old[1])
        if dr <= 0.05:
            return 40.0
        return max(12.0, min(40.0, (tick - old[0]) / dr))

    def _end_in(self, tick, share, end):
        old = None
        for t, _, s in self.hist:
            if tick - 50 <= t < tick:
                old = (t, s)
                break
        if old is None or share <= 0:
            return INF
        rate = (share - old[1]) / max(1, tick - old[0])
        if rate <= 1e-6:
            return INF
        return 0.75 * (end - share) / rate

    # ---------- main ----------
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            key = tuple(last)
            if not res.get("ticks"):
                self.bad.add((tick, key))
            if last[0] == "get" and len(last) >= 2:
                if len(last) >= 3 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip.add(last[1])

        def ok(cmd):
            return (tick, tuple(cmd)) not in self.bad

        grid = obs["grid"]
        nodes = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        walls = set(tuple(c) for c in (grid.get("walls") or []))
        nodes |= burning
        nodes -= walls
        sf = grid.get("safe_rows_from", 11)
        share = obs.get("burning_share", 0.0)
        end = obs.get("end_share", 0.5)

        T = self._speed(tick, len(burning))
        end_in = self._end_in(tick, share, end)
        self.hist.append((tick, len(burning), share))
        if len(self.hist) > 300:
            self.hist = self.hist[-300:]
        dl = min(obs["ticks_left"], end_in)

        costs = obs.get("costs") or {}
        step = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        loss = costs.get("item_loss_per_tick", 0.02)
        health = obs["health"]
        margin = 6

        people = obs.get("people") or {}
        pids = set(people.get("ids") or [])
        bag = obs.get("bag") or []
        with_p = bool(people.get("with_robot")) or any(b in pids for b in bag)
        home = obs.get("home") or {}
        home_t = home.get("ticks")

        # 1. person aboard: straight home
        if with_p:
            if home_t is not None and ok(("home",)):
                return ("home",)
            if ok(("home", True)):
                return ("home", True)
            return None

        # fire arrival estimate (8-neighbour, conservative)
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in D8:
                n = (c[0] + dx, c[1] + dy)
                if n in nodes and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def F(c):
            d = fd.get(c)
            return INF if d is None else d * T * 0.8

        robot = tuple(obs["robot"]["cell"])

        # earliest safe arrival from the robot
        A = {robot: 0}
        hp = [(0, robot)]
        while hp:
            t, c = heapq.heappop(hp)
            if t > A.get(c, INF):
                continue
            for dx, dy in D4:
                n = (c[0] + dx, c[1] + dy)
                if n not in nodes:
                    continue
                nt = t + step
                if nt + margin <= F(n) and nt < A.get(n, INF):
                    A[n] = nt
                    heapq.heappush(hp, (nt, n))

        # distance home avoiding current fire
        Dh = {}
        dq = deque()
        for c in nodes:
            if c[1] >= sf and c not in burning:
                Dh[c] = 0
                dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in D4:
                n = (c[0] + dx, c[1] + dy)
                if n in nodes and n not in burning and n not in Dh:
                    Dh[n] = Dh[c] + 1
                    dq.append(n)

        def latest(s_out):
            L = {}
            h = []
            for c in nodes:
                if c[1] >= sf:
                    v = F(c) - margin - drop_t
                    if v >= 0:
                        L[c] = v
                        h.append((-v, c))
            heapq.heapify(h)
            while h:
                nv, c = heapq.heappop(h)
                v = -nv
                if v < L.get(c, -1):
                    continue
                for dx, dy in D4:
                    n = (c[0] + dx, c[1] + dy)
                    if n not in nodes:
                        continue
                    cand = min(F(n) - margin, v - s_out)
                    if cand >= 0 and cand > L.get(n, -1):
                        L[n] = cand
                        heapq.heappush(h, (-cand, n))
            return L

        def plan(it, act, L, s_out):
            x, y = it["cell"]
            best = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (x + dx, y + dy)
                    if r not in A:
                        continue
                    td = A[r] + act
                    if td > L.get(r, -1):
                        continue
                    dh = Dh.get(r)
                    if dh is None:
                        continue
                    tot = td + dh * s_out + drop_t
                    if best is None or tot < best[1]:
                        best = (td, tot)
            return best

        floor = [i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0.05]
        persons = [i for i in floor if i["id"] in pids or i.get("kind") == "person"]
        pset = set(i["id"] for i in persons)
        things = [i for i in floor if i["id"] not in pset]
        help_t = people.get("help_up_ticks") or 20
        slow = people.get("slow") or 2
        p_loss = people.get("loss_per_tick_in_fire") or 0.05

        def ev(i, t):
            v = i["value"]
            if i.get("burning"):
                rate = p_loss if i["id"] in pset else loss
                v -= i["start"] * rate * t
            return v

        L4 = latest(step)
        L8 = None
        safe_persons = []
        if persons:
            L8 = latest(step * slow)
            for p in persons:
                if p["id"] in self.skip or p["value"] < 3:
                    continue
                pl = plan(p, help_t, L8, step * slow)
                if pl and pl[1] + 10 < dl:
                    safe_persons.append((p, pl))

        # 2. carrying items
        if bag:
            if home_t is None:
                return ("home", True) if ok(("home", True)) else None
            if home_t + 15 >= dl:
                return ("home",) if ok(("home",)) else ("home", True)
            best, bs = None, 0.0
            for i in things:
                if i["id"] in self.skip:
                    continue
                pl = plan(i, pick_t, L4, step)
                if not pl:
                    continue
                td, tot = pl
                if td > 50 or tot + 10 >= dl:
                    continue
                if safe_persons and td > 20:
                    continue
                if share > 0.75 * end and td > 14:
                    continue
                v = ev(i, td)
                if v <= 0.05:
                    continue
                s = v / max(1.0, tot - home_t)
                if s > bs:
                    best, bs = i, s
            if best is not None and bs >= 0.03 and ok(("get", best["id"])):
                return ("get", best["id"])
            return ("home",) if ok(("home",)) else ("home", True)

        # 3. empty bag: person, if the slow way home stays open
        if safe_persons:
            p, pl = max(safe_persons, key=lambda x: (ev(x[0], x[1][0]), -x[1][1]))
            if ok(("get", p["id"])):
                return ("get", p["id"])

        # 4. empty bag: safe items
        best, bs = None, 0.0
        for i in things:
            if i["id"] in self.skip:
                continue
            pl = plan(i, pick_t, L4, step)
            if not pl:
                continue
            td, tot = pl
            if tot + 10 >= dl:
                continue
            v = ev(i, td)
            if v <= 0.05:
                continue
            s = v / max(1.0, tot)
            if s > bs:
                best, bs = i, s
        if best is not None and ok(("get", best["id"])):
            return ("get", best["id"])

        # 5. nothing safe: free bets (bag empty, banked value is kept whatever happens)
        if obs["ticks_left"] < 40 or dl < 40:
            return None
        bestc, bv = None, 0.0
        for i in floor:
            if i["id"] in self.skip or i.get("ticks_to_get") is None:
                continue
            if i["ticks_to_get"] >= dl:
                continue
            w = 0.6 if i["id"] in pset else 1.0
            v = ev(i, i["ticks_to_get"]) * w
            if v > bv and v > 0.5:
                bestc, bv = i, v
        if bestc is not None and ok(("get", bestc["id"])):
            return ("get", bestc["id"])

        # 6. through fire, only if the health cost looks bearable
        if health < 40:
            return None
        cf = {robot: 0}
        dq = deque([robot])
        while dq:
            c = dq.popleft()
            for dx, dy in D4:
                n = (c[0] + dx, c[1] + dy)
                if n not in nodes:
                    continue
                w = 1 if n in burning else 0
                nd = cf[c] + w
                if nd < cf.get(n, INF):
                    cf[n] = nd
                    if w:
                        dq.append(n)
                    else:
                        dq.appendleft(n)
        ch = {}
        dq = deque()
        for c in nodes:
            if c[1] >= sf:
                ch[c] = 1 if c in burning else 0
        for c in sorted(ch, key=lambda k: ch[k]):
            dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in D4:
                n = (c[0] + dx, c[1] + dy)
                if n not in nodes:
                    continue
                w = 1 if n in burning else 0
                nd = ch[c] + w
                if nd < ch.get(n, INF):
                    ch[n] = nd
                    if w:
                        dq.append(n)
                    else:
                        dq.appendleft(n)
        bestc, bv = None, 0.0
        for i in floor:
            if i["id"] in self.skip_fire or i["value"] < 1.0:
                continue
            isp = i["id"] in pset
            s_out = step * slow if isp else step
            act = help_t if isp else pick_t
            x, y = i["cell"]
            cost = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (x + dx, y + dy)
                    if r not in cf or r not in ch:
                        continue
                    rb = 1 if r in burning else 0
                    hc = 2.0 * (cf[r] * step + (ch[r] - rb) * s_out + rb * act)
                    if cost is None or hc < cost:
                        cost = hc
            if cost is None or cost * 1.5 + 10 >= health:
                continue
            v = i["value"] * (0.7 if isp else 1.0)
            if v > bv:
                bestc, bv = i, v
        if bestc is not None and ok(("get", bestc["id"], True)):
            return ("get", bestc["id"], True)
        return None
```