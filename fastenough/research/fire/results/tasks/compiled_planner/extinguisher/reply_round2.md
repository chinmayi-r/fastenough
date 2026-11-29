The recorded games show four patterns, and the new program is built around them:

1. **Threatened items first, one big trip.** The planner fetched the items nearest the fire's source first, gathered several on one trip, and picked up nearby items on the way back. It banked once or twice, not after every pick.
2. **Sprays and waits were wasted.** Room 102 repeated the same failed spray about 50 times in a row (decision 10 onward, partly hidden), and room 108 did the same. Waiting after everything was banked did nothing. The extinguisher only helped to open a way through fire.
3. **Where the previous program lost to the reflex (rooms 113, 118).** It went out again after banking and the way home closed, or it left valuable items until the fire took them.

What the new program does:

- **Short search over trips.** Each decision searches a few trip plans (pick orders, with optional trips home in between). It replans every decision and runs the first step.
- **Forecast fire arrival per cell.** Each cell's fire time is its distance from the fire times a spread rate. That rate is re-estimated from how the fire has actually spread.
- **Only banked value counts.** A plan scores only what reaches the safe strip before the forecast fire, the 500-tick cap, or the estimated half-floor end.
- **Safety margin.** The margin grows with the value carried and with how far ahead the plan looks. So big bags get banked early, and threatened items come first without a hand-tuned urgency.
- **Spray only to open a route.** When trapped with a bag, or when an item is cut off, it sprays the first burning cell on the best path through fire. Any failed command is not repeated for a while.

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
        self.total = self.rules.get("total_value") or 30.0
        self.banned = {}
        self.hist = []
        self.ests = [9.0]
        self.T = 8.0
        self.prevF = None
        self.prevB = None
        self.prev_tick = None
        self.last_tick = None
        self.same = 0
        self.W = 6

    # ------------------------------------------------------------ helpers
    def is_banned(self, cmd, tick):
        return self.banned.get(_key(cmd), -1) >= tick

    def tbfs(self, start, t0, openc, F, safe_from, T, M, slope=0.0):
        arr = {start: t0}
        best, bc = None, None
        if start[1] >= safe_from:
            best, bc = t0, start
        q = deque([start])
        while q:
            c = q.popleft()
            tn = arr[c] + self.tpc
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in arr or n not in openc:
                    continue
                f = F.get(n)
                if f is not None and (f == 0 or tn > f * T - M - slope * tn):
                    continue
                arr[n] = tn
                if n[1] >= safe_from and (best is None or tn < best):
                    best, bc = tn, n
                q.append(n)
        return arr, best, bc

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
                return path[i]
        return None

    def can_spray(self, obs, aim, tick):
        ext = obs.get("extinguisher")
        if not ext or aim is None:
            return False
        if (ext.get("charges") or 0) <= 0:
            return False
        if not ext.get("held"):
            ca = ext.get("cells_away")
            if ca is None or ca > 8:
                return False
        return not self.is_banned(("spray", tuple(aim)), tick)

    # ------------------------------------------------------------ planner
    def plan(self, robot, bagv, items, openc, F, T, safe_from, deadline,
             tick, reach_of, home_banned):
        lam = 0.0001 * self.total
        root = (robot, 0, bagv, 0.0, frozenset(), None)
        best_first, best_score = None, -INF
        frontier = [root]
        root_valid = True
        for depth in range(14):
            children = {}
            for s in frontier:
                cell, t, carried, banked, seen, first = s
                if s is root and carried > 0 and home_banned:
                    root_valid = False
                    continue
                M = 4.0 + 0.25 * carried
                arr, st, sc = self.tbfs(cell, t, openc, F, safe_from, T, M, 0.04)
                if carried > 0:
                    if st is None or st + self.drop > deadline:
                        if s is root:
                            root_valid = False
                        continue
                    th = st + self.drop
                    fin = banked + carried
                    score = fin - lam * th
                    f1 = first or ("home",)
                    if score > best_score:
                        best_score, best_first = score, f1
                    k = (seen, 0, sc)
                    ch = (sc, th, 0.0, fin, seen, f1)
                    old = children.get(k)
                    if old is None or (fin - lam * th) > (old[3] + old[2] - lam * old[1]):
                        children[k] = ch
                else:
                    if first is not None:
                        score = banked - lam * t
                        if score > best_score:
                            best_score, best_first = score, first
                for it in items:
                    iid = it["id"]
                    if iid in seen:
                        continue
                    if s is root and self.is_banned(("get", iid), tick):
                        continue
                    ic = tuple(it["cell"])
                    cand = [(arr[r], r) for r in reach_of(ic) if r in arr]
                    if not cand:
                        continue
                    tr, r = min(cand)
                    tp = tr + self.pick
                    if tp > deadline:
                        continue
                    st0 = it.get("start", it.get("value", 0)) or 0
                    lp = self.loss * st0
                    v = it.get("value", 0) or 0
                    if it.get("burning"):
                        v -= lp * tp
                    else:
                        f = F.get(ic)
                        if f is not None and tp > f * T:
                            v -= lp * (tp - f * T) * 0.6
                    if v < 0.1:
                        continue
                    nc = carried + v
                    f1 = first or ("get", iid)
                    nseen = seen | frozenset([iid])
                    k = (nseen, 1, r)
                    ch = (r, tp, nc, banked, nseen, f1)
                    old = children.get(k)
                    if old is None or (banked + nc - lam * tp) > (old[3] + old[2] - lam * old[1]):
                        children[k] = ch
            if not children:
                break
            lst = sorted(children.values(),
                         key=lambda c: -(c[3] + c[2] - lam * c[1]))
            width = max(self.W, 10) if depth == 0 else self.W
            frontier = lst[:width]
        return best_first, best_score, root_valid

    # ------------------------------------------------------------ main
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

        # fire distance map (all rows)
        F = {}
        dq = deque()
        for c in burning:
            F[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in openc and n not in F:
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

        # deadline: time cap and burning share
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
            t_end = max(0.0, (end - share) / rate * 0.75)
        deadline = min(obs.get("ticks_left", 500), t_end) - 6

        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value", 0.0) or 0.0
        health = obs.get("health", 100)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]

        def reach_of(ic):
            return [(ic[0] + dx, ic[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if (ic[0] + dx, ic[1] + dy) in openc]

        # ---------- forecast plan
        first, score, root_valid = self.plan(
            robot, bagv if bag else 0.0, items, openc, F, T, safe_from, deadline,
            tick, reach_of, self.is_banned(("home",), tick))
        if first is not None:
            if first[0] == "get" and not self.is_banned(("get", first[1]), tick):
                return ("get", first[1])
            if first[0] == "home" and bag and not self.is_banned(("home",), tick):
                return ("home",)

        is_safe = lambda c: c[1] >= safe_from

        # ---------- bag in hand, no safe plan: bank it however possible
        if bag:
            if obs.get("home") is not None and not self.is_banned(("home",), tick):
                return ("home",)
            path = self.mf_path(robot, is_safe, openc, burning)
            aim = self.aim_on(path, burning)
            if self.can_spray(obs, aim, tick):
                return ("spray", tuple(aim))
            if not self.is_banned(("home", True), tick):
                return ("home", True)
            return ("wait", 3) if obs.get("ticks_left", 0) > 3 else None

        # ---------- empty bag: reachable now (only the item is at risk)
        best, bests = None, 0.0
        for it in items:
            if it.get("value", 0) <= 0.1 or it.get("ticks_to_get") is None:
                continue
            if self.is_banned(("get", it["id"]), tick):
                continue
            ic = tuple(it["cell"])
            hbest = None
            for r in reach_of(ic):
                if r in burning:
                    continue
                _, hs, _ = self.tbfs(r, 0, openc, F, safe_from, 1e9, 0)
                if hs is not None and (hbest is None or hs < hbest):
                    hbest = hs
            if hbest is None:
                continue
            tot = it["ticks_to_get"] + hbest + self.drop
            if tot > deadline + 10:
                continue
            s = it["value"] / (tot + 12.0)
            if s > bests:
                best, bests = it, s
        if best is not None:
            return ("get", best["id"])

        # ---------- empty bag: items cut off by fire
        best, bests, binfo = None, 0.0, None
        for it in items:
            if it.get("value", 0) < 0.5:
                continue
            ic = tuple(it["cell"])
            rs = set(reach_of(ic))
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
            if ln * self.tpc + self.pick + self.drop > deadline:
                continue
            s = it["value"] / (ln * self.tpc + 15.0 + 20.0 * (nb_in + nb_out))
            if s > bests:
                best, bests, binfo = it, s, (pin, nb_in, nb_out)
        if best is not None:
            pin, nb_in, nb_out = binfo
            aim = self.aim_on(pin, burning)
            if nb_in > 0 and self.can_spray(obs, aim, tick):
                return ("spray", tuple(aim))
            dmg = (nb_in + nb_out) * self.tpc * self.hloss
            if pin[-1] in burning:
                dmg += self.pick * self.hloss
            if health > 1.6 * dmg + 20 and not self.is_banned(("get", best["id"], True), tick):
                return ("get", best["id"], True)

        return None
```