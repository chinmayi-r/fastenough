The reviews show five things:

- The opening decision matters most. At tick 0 the gains were +0.43, +0.39, +0.25, +0.20, +0.20 and +0.13. In those openings the program goes after the single biggest item, while the planner first clears the items the fire will reach soon.
- Gains stay large (+0.14 to +0.33) for roughly the first 60 ticks, while most of the value is still on the floor.
- After about tick 120, nearly every gain is 0 or under 0.09. The fire has already decided most of the room, and both deciders usually agree.
- When there are fewer than two real options, the gain is 0.
- Going home through fire was worth +0.37 once, early, at full health and with most value still on the floor. Later through-fire decisions gained nothing.

The cost of thinking is the fire spreading while the robot stands still. That cost is moderate at 15 ticks and large at 50, and worst when the robot carries a bag near the fire. So the router estimates the gain from the tick, the share of value still on the floor and the number of options. It thinks only if that beats a cost that grows with `think_ticks` and the danger to the bag, within a small budget of thinks per episode.

```python
import math


class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        try:
            self.tt = float(self.rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15.0
        try:
            self.total = float(self.rules.get("total_value") or 0.0)
        except Exception:
            self.total = 0.0
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
        # budget of thinks per episode
        self.budget = 6 if self.tt <= 20 else 2
        self.used = 0
        self.first = True

    def think(self, obs, proposed):
        try:
            ans = self._think(obs, proposed)
        except Exception:
            ans = False
        self.first = False
        if ans:
            self.used += 1
        return bool(ans)

    # ------------------------------------------------------------------
    def _think(self, obs, proposed):
        if self.used >= self.budget:
            return False
        tt = self.tt
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        if ticks_left < tt + 60:
            return False
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or self.end_share
        if share > end_share - 0.12:
            return False

        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        health = obs.get("health", 100) or 0
        if health < 50:
            return False

        total = obs.get("total_value") or self.total or 0.0
        if total <= 0:
            return False
        items = obs.get("items") or []
        floor = [it for it in items
                 if it.get("where") == "floor"
                 and (it.get("value") or 0.0) > 0.3]
        floor_val = sum((it.get("value") or 0.0) for it in floor)
        frac = floor_val / total
        if frac < 0.08:
            return False
        reachable = [it for it in floor if it.get("ticks_to_get") is not None]

        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        home = obs.get("home") or {}
        ht = home.get("ticks")

        # distance from robot to the nearest burning cell (Chebyshev)
        rc = robot.get("cell") or [0, 0]
        burning = (obs.get("grid") or {}).get("burning") or []
        fdist = 99
        for c in burning:
            d = max(abs(c[0] - rc[0]), abs(c[1] - rc[1]))
            if d < fdist:
                fdist = d

        p = list(proposed) if proposed is not None else None
        through_fire = bool(p) and any(x is True for x in p[1:])
        going_home = bool(p) and p[0] == "home"

        # ---------------- estimated gain ----------------
        if self.first or tick == 0:
            base = 0.20
        elif tick < 70:
            base = 0.12
        elif tick < 130:
            base = 0.05
        elif tick < 200:
            base = 0.02
        else:
            base = 0.005

        if p is None:
            # program gives up; the planner may still find something
            if not floor:
                return False
            gain = 0.6 * base * frac
        elif going_home and through_fire:
            # no fire-free way home: planner sometimes fetches more first
            if health < 80 or not floor:
                return False
            gain = 1.2 * base * frac
        else:
            n_opt = len(reachable)
            if n_opt < 2:
                return False
            opt_f = 1.0 if n_opt >= 4 else (0.6 if n_opt == 3 else 0.35)
            gain = base * frac * opt_f

        # ---------------- estimated cost ----------------
        cost = tt * 0.0015
        # fire pressure: a faster burning room makes standing still costlier
        cost *= 1.0 + 3.0 * share
        if bag:
            bag_frac = bag_value / total
            if ht is None:
                danger = 1.0
            else:
                # can the fire reach us / the route while we stand?
                slack = fdist * 9.0 - (tt + ht)
                danger = 0.0 if slack > 40 else (0.5 if slack > 0 else 1.0)
            cost += bag_frac * danger * 0.5
            if danger >= 1.0 and tt > 20:
                return False
        if fdist <= 1:
            cost += 0.03

        return gain > cost
```