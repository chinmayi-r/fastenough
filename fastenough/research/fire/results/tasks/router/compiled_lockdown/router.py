class Router:
    def __init__(self, rules):
        rules = rules or {}
        try:
            self.tt = int(rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15
        try:
            self.total = float(rules.get("total_value", 0.0) or 0.0)
        except Exception:
            self.total = 0.0
        if self.tt <= 25:
            self.budget = 6
            self.window = 115      # think only before this tick
            self.max_share = 0.09
        else:
            self.budget = 2
            self.window = 70
            self.max_share = 0.05
        self.used = 0

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False

    def _think(self, obs, proposed):
        tt = self.tt
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        health = obs.get("health", 100) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        robot = obs.get("robot") or {}
        in_fire = bool(robot.get("in_fire"))
        bag = obs.get("bag") or []
        total = obs.get("total_value") or self.total or 1.0

        items = obs.get("items") or []
        floor = [it for it in items
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05]
        floor_val = sum(float(it.get("value") or 0) for it in floor)
        floor_frac = floor_val / float(total) if total else 0.0

        # Never stand still in fire or when health is low.
        if in_fire or health < 40:
            return False
        # Not enough time left for thinking to pay.
        if ticks_left < tt + 50:
            return False

        # The program would quit: thinking costs nothing that would be kept anyway.
        if proposed is None:
            if bag or (floor_frac > 0.05 and health >= 50):
                return True
            return False

        if self.used >= self.budget:
            return False

        # Too little left to win.
        if floor_frac < 0.25:
            return False

        # Tick 0: the first choice matters most.
        if tick == 0:
            self.used += 1
            return True

        if tick >= self.window or share > self.max_share:
            # One exception: an early walk home through fire while much is still out.
            if (proposed[0] == "home" and len(proposed) > 1 and proposed[1] is True
                    and tick < self.window + 20 and share < 0.08
                    and floor_frac >= 0.4 and self.used < self.budget):
                self.used += 1
                return True
            return False

        # Trivial choice: a single candidate and the program fetches it.
        reachable = [it for it in floor if it.get("ticks_to_get") is not None]
        if proposed[0] == "get" and len(reachable) <= 1:
            return False

        kind = proposed[0]
        if kind == "home":
            # Early trips home with much value still out were often wrong.
            if bag and len(reachable) >= 2:
                self.used += 1
                return True
            if len(proposed) > 1 and proposed[1] is True:
                self.used += 1
                return True
            return False
        if kind == "get":
            # A cheap greedy grab of a near item early on was often the mistake.
            self.used += 1
            return True
        return False
