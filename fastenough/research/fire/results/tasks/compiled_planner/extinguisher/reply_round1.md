Recorded games show:

- **What works:** the planner gathers several items per trip and banks once, which beats the reflex's bank-after-every-pick.
- **Bags lost:** most were lost after banking, on trips that crossed fire (rooms 103, 105, 106, 109) or on a later "home through fire" that killed the robot.
- **Wasted decisions:** in rooms 102 and 108 the planner repeated a failed spray dozens of times at 0 ticks. After banking, it also stood in growing fire until it died.

What this program does differently:

- **Batching with a fire forecast.** It predicts when fire reaches each cell (fire distance × an estimated ticks-per-cell, re-estimated from how the fire actually grows). It only fetches an item if a predicted fire-free return still exists before the ticks run out or half the floor burns.
- **Item order.** Items are ranked by value per extra tick of the round trip, with a bonus for items about to burn.
- **Blocked way home with a full bag.** It first sprays the first burning cell on the least-fire route, and only then goes home through fire.
- **Blocked items with an empty bag.** It sprays the route open, or crosses fire only when the estimated health cost is small.
- **No repeated failures.** A failed command is barred for a while, and repeated calls at the same tick are stopped.
- **Clean stop.** With nothing left worth fetching, it stops.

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

    # ------------------------------------------------------------------ helpers
    def is_banned(self, cmd, tick):
        return self.banned.get(_key(cmd), -1) >= tick

    def tbfs(self, start, t0, openc, F, safe_from, T, M):
        arr = {start: t0}
        safe_t = t0 if start[1] >= safe_from else None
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
                if n[1] >= safe_from and (safe_t is None or tn < safe_t):
                    safe_t = tn
                q.append(n)
        return arr, safe_t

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

    # ------------------------------------------------------------------ main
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

        # fire distance map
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

        # deadline from time cap and burning share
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

        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value", 0.0) or 0.0
        health = obs.get("health", 100)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]

        def reach_of(ic):
            return [(ic[0] + dx, ic[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if (ic[0] + dx, ic[1] + dy) in openc]

        M = 6.0
        arrR, hs0 = self.tbfs(robot, 0, openc, F, safe_from, T, M)
        H0 = hs0 + self.drop if hs0 is not None else None
        base = H0 if H0 is not None else 0

        # ---------- feasible, forecast-safe item
        best, bests = None, 0.0
        for it in items:
            if it.get("value", 0) <= 0.05 or it.get("ticks_to_get") is None:
                continue
            if self.is_banned(("get", it["id"]), tick):
                continue
            ic = tuple(it["cell"])
            cand = [(arrR[r], r) for r in reach_of(ic) if r in arrR]
            if not cand:
                continue
            tr, r = min(cand)
            tp = tr + self.pick
            st = it.get("start", it["value"])
            lp = self.loss * st
            v = it["value"]
            if it.get("burning"):
                v -= lp * tp
            else:
                f = F.get(ic)
                if f is not None and tp > f * T:
                    v -= lp * (tp - f * T) * 0.5
            if v < 0.1:
                continue
            Mh = 6.0 + 0.2 * (bagv + v)
            _, hs = self.tbfs(r, tp, openc, F, safe_from, T, Mh)
            if hs is None:
                continue
            th = hs + self.drop
            if th > deadline:
                continue
            extra = max(0.0, th - base)
            fr = [F[c] for c in reach_of(ic) if c in F]
            threat = min(fr) * T if fr else INF
            urg = 1.0 + (30.0 / (threat + 30.0) if threat < INF else 0.0)
            s = v / (extra + 12.0) * urg
            if s > bests:
                best, bests = it, s
        if best is not None:
            return ("get", best["id"])

        is_safe = lambda c: c[1] >= safe_from

        # ---------- bag in hand: bank it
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

        # ---------- empty bag: reachable now (bold, nothing to lose but time)
        best, bests = None, 0.0
        for it in items:
            if it.get("value", 0) <= 0.1 or it.get("ticks_to_get") is None:
                continue
            if self.is_banned(("get", it["id"]), tick):
                continue
            ic = tuple(it["cell"])
            cand = [(arrR_s, r) for r in reach_of(ic)
                    for arrR_s in [None] if r in openc and r not in burning]
            _, hs = None, None
            hbest = None
            for _, r in cand:
                _, hs = self.tbfs(r, 0, openc, F, safe_from, 1e9, 0)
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