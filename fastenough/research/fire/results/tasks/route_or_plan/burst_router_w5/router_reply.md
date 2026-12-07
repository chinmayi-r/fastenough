The reviews show a clear pattern:

- **The opening decision matters most.** Gains at tick 0 average about 0.17 (up to 0.43). The program grabs the big or near item, while the planner first takes the item the fire will reach soonest.
- **Early to mid "bank now" calls also cost a lot.** When the program heads home with a small bag while items sit close by or on the far side, gains run from 0.04 to 0.23.
- **Thinking is worth nothing in some cases.** These are:
  - commands that walk through fire;
  - the last reachable item;
  - banking when nothing reachable is left;
  - most moves after about tick 190 (gains there are 0 to 0.09, mostly 0).
- **The cost of thinking grows with the stakes.** It scales with `think_ticks` and with how much value is still out on the floor. Standing still is worse when the fire is already large or the robot or bag is exposed.
- **The rule this gives:** a phase-based expected gain, compared with a tick cost. On top of that, a per-episode budget, and hard vetoes for fire crossings, low health, being in fire, and little time left.

```python
class Router:
    def __init__(self, rules):
        rules = rules or {}
        try:
            self.tt = float(rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15.0
        try:
            self.total = float(rules.get("total_value", 0) or 0)
        except Exception:
            self.total = 0.0
        self.budget = 7 if self.tt <= 20 else 3
        self.used = 0
        self.thought_on_none = False

    def think(self, obs, proposed):
        try:
            return bool(self._think(obs, proposed))
        except Exception:
            return False

    def _think(self, obs, proposed):
        if self.used >= self.budget:
            return False
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        if ticks_left < self.tt + 60:
            return False
        health = obs.get("health", 100) or 0
        if health < 60:
            return False
        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        if share > 0.6 * end_share:
            return False

        # Commands that cross fire: planner always agreed.
        if proposed is not None:
            if any(x is True for x in proposed[1:] if not isinstance(x, (tuple, list))):
                return False

        total = self.total or (obs.get("total_value") or 0.0)
        if total <= 0:
            return False
        bag = obs.get("bag") or []
        home = obs.get("home") or {}
        if bag and home.get("ticks") is None:
            return False

        items = obs.get("items") or []
        reach = []
        for it in items:
            if it.get("where") != "floor":
                continue
            if it.get("kind", "item") == "person":
                continue
            v = it.get("value") or 0.0
            if v <= 0.3 or it.get("ticks_to_get") is None:
                continue
            reach.append(it)
        reach_val = sum((it.get("value") or 0.0) for it in reach)
        frac = reach_val / total

        if proposed is None:
            if self.thought_on_none or frac < 0.1 or self.tt > 20:
                return False
            self.thought_on_none = True
            self.used += 1
            return True

        kind = proposed[0]
        n = len(reach)
        if n == 0:
            return False
        if kind == "get" and n <= 1:
            return False

        # expected gain by phase
        if tick == 0:
            base = 0.40
        elif tick < 60:
            base = 0.25
        elif tick < 130:
            base = 0.15
        elif tick < 190:
            base = 0.07
        else:
            base = 0.03

        if kind == "home" and bag:
            near = [it for it in reach
                    if (it.get("cells_away") is not None and it.get("cells_away") <= 3)]
            if near:
                base *= 1.4
            elif tick >= 60:
                base *= 0.7
        if n >= 4:
            base *= 1.15
        elif n == 2:
            base *= 0.7

        gain = base * frac

        # cost of standing still
        cost = (self.tt / 500.0) * frac * 1.5 * (1.0 + 4.0 * share)
        if bag:
            cost *= 1.3
        if self.tt > 20 and tick > 0:
            cost *= 1.2

        if gain > cost:
            self.used += 1
            return True
        return False
```