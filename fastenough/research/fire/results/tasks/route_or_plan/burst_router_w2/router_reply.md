The reviews show four things:

- **Tick 0 is where thinking pays most.** The first decision is often wrong: 6 of 10 rooms gain about 0.13 to 0.43, the mean is about 0.17, and nothing is burning yet.
- **The next early decisions (tick < ~60, under 3 % burning) still gain** about 0.03 to 0.33, mostly by picking up the far or high-value items first.
- **Going home early with a bag while much reachable value is left** gains about 0.07 to 0.23.
- **Thinking is wasted in three cases.** Commands that walk through fire, late states with one or two small items left, and states with little value left to save all show a gain of about 0.
- **The cost scales with `think_ticks`.** 15 ticks is cheap, so the router thinks freely early on. 50 ticks is a large part of a fire-limited episode, so it thinks only at the opening and in one or two very early, high-stakes states.

```python
class Router:
    """Decides before each program command whether to spend think_ticks on the slow planner."""

    def __init__(self, rules):
        rules = rules or {}
        try:
            self.T = float(rules.get("think_ticks", 15) or 15)
        except Exception:
            self.T = 15.0
        try:
            self.total = float(rules.get("total_value", 0) or 0)
        except Exception:
            self.total = 0.0
        self.cheap = self.T <= 25
        self.budget = 5 if self.cheap else 2
        self.used = 0
        self.decisions = 0

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False

    def _think(self, obs, proposed):
        self.decisions += 1
        first = self.decisions == 1
        if self.used >= self.budget:
            return False
        if proposed is None:
            return False
        cmd = list(proposed)
        if not cmd:
            return False
        # walking through fire: the planner agrees (gain ~0)
        if any(x is True for x in cmd[1:]):
            return False

        tick = float(obs.get("tick", 0) or 0)
        share = float(obs.get("burning_share", 0.0) or 0.0)
        ticks_left = obs.get("ticks_left")
        ticks_left = float(500 - tick if ticks_left is None else ticks_left)
        robot = obs.get("robot") or {}
        health = float(obs.get("health", 100) or 0)
        if robot.get("in_fire") or health < 60:
            return False
        if ticks_left < 3 * self.T + 60:
            return False

        bag = obs.get("bag") or []
        bag_value = float(obs.get("bag_value", 0.0) or 0.0)
        home = obs.get("home") or {}
        if bag and home.get("ticks") is None:
            return False

        total = float(obs.get("total_value", 0) or 0) or self.total or 1.0

        # reachable value still on the floor (items not burning away)
        items = obs.get("items") or []
        reach_vals = []
        for it in items:
            if it.get("where") != "floor":
                continue
            if it.get("kind", "item") == "person":
                continue
            if it.get("ticks_to_get") is None:
                continue
            v = float(it.get("value") or 0.0)
            if it.get("burning"):
                v *= 0.5
            if v >= 0.9:
                reach_vals.append(v)
        n_items = len(reach_vals)
        floor_frac = sum(reach_vals) / total
        stake = floor_frac + bag_value / total

        # --- expensive thinking: opening, and very early high-stakes states ---
        if not self.cheap:
            if first and tick <= 5 and n_items >= 5 and share < 0.02:
                self.used += 1
                return True
            if (tick < 40 and share < 0.02 and n_items >= 5
                    and floor_frac >= 0.6 and self.decisions <= 3):
                self.used += 1
                return True
            return False

        # --- cheap thinking ---
        if share >= 0.15:
            return False
        if n_items < 3 or stake < 0.3:
            return False

        want = False
        if first:
            want = True
        elif tick < 60 and share < 0.04:
            want = True
        elif cmd[0] == "home" and bag:
            # banking early while a lot can still be fetched
            if floor_frac >= 0.25 and share < 0.10 and tick < 200:
                want = True
        elif cmd[0] == "get" and tick < 150 and share < 0.08 and floor_frac >= 0.35:
            want = True

        if want:
            self.used += 1
        return want
```