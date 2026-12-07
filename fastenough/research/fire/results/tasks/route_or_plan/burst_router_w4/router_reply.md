The reviews point to four patterns:

- **The first decision matters most.** At tick 0 the planner gains +0.13 to +0.43 in six of ten rooms.
- **Early, with little fire, there is a lot to gain.** Gains run about 0.05 to 0.33 before tick ~150 while under 10 % of the floor burns. This holds both when the program banks a small bag too soon and when it picks a poor order.
- **Late decisions gain little.** Once 15–20 % or more burns, or after tick ~200, gains drop to 0 to 0.07. Through-fire commands and the final trip home gain 0.
- **Waiting costs most when things burn.** Each think freezes the robot while fire spreads and burning items drain. So skip it when the robot stands in fire, health is low, the way home is tight, or valuable floor items are burning.

The rule: think freely in the early, low-fire phase. With 50-tick thinks, think about once, at the start. Cap the total ticks spent thinking.

```python
class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        try:
            self.tt = int(self.rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15
        self.n_think = 0
        self.spent = 0
        self.first = True
        if self.tt <= 20:
            self.max_tick = 160
            self.max_share = 0.12
            self.budget = 6 * self.tt
        else:
            self.max_tick = 40
            self.max_share = 0.03
            self.budget = 2 * self.tt

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False

    def _think(self, obs, proposed):
        tt = self.tt
        first = self.first
        self.first = False
        if not isinstance(obs, dict) or proposed is None:
            return False
        if self.spent + tt > self.budget:
            return False

        # never think about commands through fire (planner agreed, gain 0)
        try:
            if len(proposed) > 1 and any(x is True for x in proposed[1:]):
                return False
        except Exception:
            return False

        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        health = obs.get("health", 100) or 0
        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        if health < 70:
            return False

        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        if ticks_left < 150 + tt:
            return False

        bag = obs.get("bag") or []
        home = obs.get("home") or {}
        ht = home.get("ticks")
        if bag:
            if ht is None:
                return False
            if share > 0.6 * end_share:
                return False

        items = obs.get("items") or []
        floor = [it for it in items
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05
                 and it.get("kind", "item") != "person"]
        reachable = [it for it in floor if it.get("ticks_to_get") is not None]
        if len(reachable) < 2 and not (bag and reachable):
            return False

        # value drained while standing still
        total = obs.get("total_value") or self.rules.get("total_value") or 1.0
        drain = 0.0
        for it in floor:
            if it.get("burning"):
                drain += (it.get("start") or 0.0) * 0.02 * tt
        if drain / max(total, 1e-6) > 0.04:
            return False

        # the very first decision: largest observed gains
        if first and tick <= 5 and share < 0.05:
            self._spend()
            return True

        if tick > self.max_tick or share > self.max_share:
            return False

        kind = proposed[0] if len(proposed) else None
        if kind == "home":
            # banking early with items still close by often loses value
            near = [it for it in reachable if (it.get("ticks_to_get") or 999) <= 60]
            if not near:
                return False
            if self.tt > 20:
                return False
            self._spend()
            return True
        if kind == "get":
            if self.tt > 20 and tick > 0:
                return False
            # a choice among several options is where the order matters
            if len(reachable) >= 3:
                self._spend()
                return True
        return False

    def _spend(self):
        self.n_think += 1
        self.spent += self.tt
```