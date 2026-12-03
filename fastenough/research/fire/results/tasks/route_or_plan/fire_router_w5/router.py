class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        self.think_ticks = float(self.rules.get("think_ticks", 15) or 15)
        costs = self.rules.get("costs") or {}
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.end_share = float(self.rules.get("end_share", 0.5) or 0.5)
        self.total = float(self.rules.get("total_value", 0.0) or 0.0)
        self.n = 0
        self.thinks = 0
        self.max_thinks = 7 if self.think_ticks <= 20 else 3
        self.hist = []

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False
        finally:
            self.n += 1

    def _t_end(self, obs, tick):
        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = float(ticks_left)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        end_share = float(obs.get("end_share", self.end_share) or self.end_share)
        self.hist.append((tick, share))
        old = None
        for t, s in self.hist:
            if t >= tick - 80:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate)
        else:
            # no measured spread yet: assume a typical episode length
            t_end = min(t_end, 300.0)
        return max(t_end, 1.0)

    def _think(self, obs, proposed):
        tick = obs.get("tick", 0) or 0
        t_end = self._t_end(obs, tick)
        think = self.think_ticks

        total = float(obs.get("total_value", self.total) or self.total or 1.0)
        robot = obs.get("robot") or {}
        health = float(obs.get("health", 100) or 0)
        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        home = obs.get("home") or {}
        ht = home.get("ticks")

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 0.1]
        floor_value = sum(float(it.get("value") or 0) for it in floor)
        rem = floor_value / total

        # ---------------- hard refusals: danger ----------------
        if robot.get("in_fire"):
            return False
        if health - 5 <= 0:
            return False
        if bag:
            if ht is None:
                return False
            if ht + think + 15 >= t_end:
                return False
        if think + 20 >= t_end:
            return False
        if self.thinks >= self.max_thinks:
            return False

        # ---------------- the program gives up ----------------
        if proposed is None:
            if rem > 0.03 and health > 20:
                self.thinks += 1
                return True
            return False

        if not floor:
            return False

        kind = proposed[0] if len(proposed) > 0 else None
        through_fire = any(x is True for x in proposed[1:])

        # ---------------- estimated gain ----------------
        if self.n == 0 and not bag:
            gain = 0.18
        elif tick < 70:
            gain = 0.10
        else:
            gain = 0.035
        gain *= min(1.0, 1.5 * rem)

        if kind == "get":
            if len(floor) <= 1:
                gain = 0.0
            elif len(floor) == 2:
                gain *= 0.5
        elif kind == "home":
            if bag_value < floor_value:
                gain *= 1.3
            else:
                gain *= 0.5
            if through_fire and bag_value < 0.5 * floor_value:
                gain *= 1.5

        # ---------------- estimated cost ----------------
        time_cost = think / max(t_end, 30.0) * rem * 0.7
        burn_cost = 0.0
        for it in floor:
            if it.get("burning"):
                start = float(it.get("start") or it.get("value") or 0)
                burn_cost += min(float(it.get("value") or 0), start * self.iloss * think)
        burn_cost /= total
        cost = time_cost + burn_cost
        if bag:
            cost += 0.02 * bag_value / total
        if health < 50:
            cost += 0.02

        if gain > cost + 0.01:
            self.thinks += 1
            return True
        return False
