class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        try:
            self.tt = float(self.rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15.0
        try:
            self.total = float(self.rules.get("total_value", 0) or 0)
        except Exception:
            self.total = 0.0
        self.used = 0
        self.max_thinks = 5 if self.tt <= 20 else 2

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False

    def _think(self, obs, proposed):
        if self.used >= self.max_thinks:
            return False
        if not proposed or not isinstance(proposed, (tuple, list)):
            return False
        kind = proposed[0]
        if kind not in ("get", "home"):
            return False
        # fire-crossing commands: never any gain in the reviews
        if any(p is True for p in proposed[1:]):
            return False

        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        share = obs.get("burning_share", 0.0) or 0.0
        health = obs.get("health", 100) or 0
        robot = obs.get("robot") or {}
        if robot.get("in_fire") or health < 60:
            return False
        if share > 0.3:
            return False
        if ticks_left < self.tt + 80:
            return False

        total = obs.get("total_value") or self.total or 1.0
        items = obs.get("items") or []
        reach = []
        for it in items:
            if it.get("where") != "floor":
                continue
            if it.get("kind", "item") == "person":
                continue
            v = it.get("value") or 0.0
            tg = it.get("ticks_to_get")
            if v > 0.3 and tg is not None:
                reach.append((v, tg, it.get("id")))
        if len(reach) <= 1:
            return False
        if len(reach) == 2 and kind == "get":
            return False

        rem = sum(v for v, _, _ in reach)
        frac = rem / float(total)

        # estimated gain of thinking
        if tick <= 5:
            g = 0.17
        elif tick < 60:
            g = 0.09
        elif tick < 150:
            g = 0.05
        else:
            g = 0.015
        g *= min(1.0, frac / 0.6)

        maxv = max(v for v, _, _ in reach)
        if kind == "home":
            bag_value = obs.get("bag_value", 0.0) or 0.0
            near = min(tg for _, tg, _ in reach)
            if near <= 30:
                g += 0.04
            if bag_value > 0.5 * rem:
                g *= 0.5
        elif kind == "get" and len(proposed) > 1:
            k = proposed[1]
            pv = None
            for v, _, i in reach:
                if i == k:
                    pv = v
            if pv is not None and pv < 0.6 * maxv:
                g += 0.04

        # estimated cost of standing still
        cost = self.tt * 0.0012 * (1.0 + 4.0 * share)
        bag_value = obs.get("bag_value", 0.0) or 0.0
        if bag_value > 0:
            cost += (bag_value / float(total)) * 0.05 * (self.tt / 50.0)

        if g > cost:
            self.used += 1
            return True
        return False
