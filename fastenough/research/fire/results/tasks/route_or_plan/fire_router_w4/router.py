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
        self.max_thinks = 3 if self.tt >= 40 else 7
        self.thinks = 0
        self.calls = 0

    def think(self, obs, proposed):
        try:
            ok = self._think(obs, proposed)
        except Exception:
            ok = False
        self.calls += 1
        if ok:
            self.thinks += 1
        return bool(ok)

    def _think(self, obs, proposed):
        if self.thinks >= self.max_thinks:
            return False
        tt = self.tt
        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - (obs.get("tick", 0) or 0)
        if ticks_left < tt + 40:
            return False
        share = float(obs.get("burning_share", 0.0) or 0.0)
        end_share = float(obs.get("end_share", 0.5) or 0.5)
        if share > end_share * 0.6:
            return False
        health = float(obs.get("health", 100) or 0)
        if health < 50:
            return False

        total = float(obs.get("total_value", 0) or 0) or self.total or 1.0
        items = obs.get("items") or []
        floor_val = 0.0
        n_floor = 0
        for it in items:
            if it.get("where") != "floor":
                continue
            if it.get("kind", "item") == "person":
                continue
            v = float(it.get("value") or 0.0)
            if v > 0.05:
                floor_val += v
                n_floor += 1
        rem = floor_val / total
        if n_floor == 0 or rem < 0.1:
            return False

        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        tick = float(obs.get("tick", 0) or 0)

        # cost of standing still tt ticks
        cost = tt * (0.0010 + 0.012 * share)
        if bag:
            cost += (bag_value / total) * 0.04 * (tt / 50.0)

        # rough expected gain
        if proposed is None:
            gain = 0.10 * rem
        else:
            p = list(proposed)
            kind = p[0] if p else None
            fire = any(x is True for x in p[1:])
            if self.calls == 0 and tick <= 5:
                gain = 0.17
            elif kind == "home":
                if fire:
                    gain = 0.25 * rem
                else:
                    small_bag = bag_value / total < 0.35
                    gain = (0.10 if small_bag else 0.06) * rem
                    if rem < 0.2:
                        gain = 0.0
            elif kind == "get":
                if fire:
                    gain = 0.0
                elif tick <= 70:
                    gain = 0.11 * rem * min(1.0, n_floor / 6.0)
                else:
                    gain = 0.04 * rem
            else:
                gain = 0.03 * rem

        return gain > cost
