import math


class Router:
    """Decides whether to pay think_ticks for the slow planner before a command."""

    def __init__(self, rules):
        rules = rules or {}
        self.think_ticks = rules.get("think_ticks", 15) or 15
        self.total = float(rules.get("total_value", 0.0) or 0.0)
        self.end_share = rules.get("end_share", 0.5) or 0.5
        # at most a few thinks per episode; fewer when each one is expensive
        self.budget = 4 if self.think_ticks <= 20 else 2
        self.used = 0
        self.calls = 0

    # ------------------------------------------------------------------
    def think(self, obs, proposed):
        try:
            ans = self._think(obs, proposed)
        except Exception:
            ans = False
        self.calls += 1
        if ans:
            self.used += 1
        return bool(ans)

    # ------------------------------------------------------------------
    def _think(self, obs, proposed):
        if self.used >= self.budget:
            return False
        T = float(self.think_ticks)

        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        health = obs.get("health", 100) or 0
        if health < 50:
            return False

        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - (obs.get("tick", 0) or 0)
        if ticks_left < T + 40:
            return False

        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or self.end_share
        if share > 0.6 * end_share:
            return False

        total = float(obs.get("total_value") or self.total or 0.0)
        if total <= 0:
            return False

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6]
        floor_val = sum(float(it.get("value") or 0) for it in floor)
        reach_val = sum(float(it.get("value") or 0) for it in floor
                        if it.get("ticks_to_get") is not None)
        rem = floor_val / total
        rem_reach = reach_val / total
        if rem < 0.08:
            return False

        bag = obs.get("bag") or []
        tick = obs.get("tick", 0) or 0

        # distance (Manhattan) from robot to nearest burning cell
        burning = (obs.get("grid") or {}).get("burning") or []
        rc = robot.get("cell") or [0, 0]
        fd = 99
        for c in burning:
            d = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
            if d < fd:
                fd = d
        # with a bag, don't stand still where the fire can reach us meanwhile
        if bag and fd * 9.0 < 0.8 * T + 10:
            return False
        if not bag and fd <= 1 and T > 20:
            return False

        kind = proposed[0] if proposed else None
        through_fire = bool(proposed) and len(proposed) > 1 and proposed[1] is True

        # ---- estimated gain of thinking ----
        if self.calls == 0 and tick < 5:
            est = 0.17 * rem
        elif proposed is None:
            est = 0.10 * rem
        elif kind == "home":
            if through_fire:
                est = 0.30 * rem
            elif rem_reach > 0.1:
                est = 0.25 * rem_reach
            else:
                est = 0.0
        elif kind == "get":
            if through_fire:
                est = 0.02 * rem
            elif tick < 80:
                est = 0.13 * rem
            elif tick < 150:
                est = 0.06 * rem
            else:
                est = 0.02 * rem
        else:
            est = 0.03 * rem

        # ---- estimated cost of standing still T ticks ----
        growth = 1.0 + 3.0 * share / end_share
        cost = T * 0.0019 * growth
        if fd < 4:
            cost *= 1.5
        # items currently burning lose value while we stand
        burn_loss = 0.0
        for it in floor:
            if it.get("burning"):
                burn_loss += float(it.get("start") or 0) * 0.02 * T
        cost += min(burn_loss, floor_val) / total * 0.5

        return est > cost
