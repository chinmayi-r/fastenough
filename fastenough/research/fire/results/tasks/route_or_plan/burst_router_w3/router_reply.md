The reviews show four patterns:

- **Early choices carry the big gains.** The first one to three choices of an episode gain +0.1 to +0.43 (tick 0 in rooms 100, 101, 102, 105, 106 and 109). By then the fire has barely spread, so standing still costs little.
- **Banking too soon also loses.** When the program heads home early while many reachable items remain, the gain is +0.14 to +0.23 (room 100 t96, 105 t14, 107 t104).
- **Late choices gain almost nothing.** Gains are ~0 once two or fewer reachable items remain, once 15–20 % or more of the floor burns, and for every walk through fire.
- **Thinking is risky when the bag is exposed.** If the robot stands in fire, has low health, or the fire is close to a full bag, waiting can lose the bag.
- **Thinking is nearly free when the program quits.** If it returns None with an empty bag, the banked score is safe whatever happens.
- **The budget should follow `think_ticks`.** At 15 ticks, think several times in the first ~150 ticks. At 50, think only once or twice, right at the start.

```python
from collections import deque


class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        try:
            self.tt = int(self.rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15
        self.used = 0
        self.calls = 0
        if self.tt >= 40:
            self.budget = 2
            self.tick_limit = 60
            self.share_limit = 0.06
        else:
            self.budget = 5
            self.tick_limit = 160
            self.share_limit = 0.15

    def think(self, obs, proposed):
        try:
            r = self._think(obs, proposed)
        except Exception:
            r = False
        self.calls += 1
        if r:
            self.used += 1
        return bool(r)

    # ------------------------------------------------------------------
    def _fire_dist(self, obs, cell):
        grid = obs.get("grid") or {}
        burning = grid.get("burning") or []
        if not burning:
            return 99
        best = 99
        for c in burning:
            try:
                d = abs(c[0] - cell[0]) + abs(c[1] - cell[1])
            except Exception:
                continue
            if d < best:
                best = d
        return best

    def _think(self, obs, proposed):
        if not isinstance(obs, dict):
            return False
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        robot = obs.get("robot") or {}
        rcell = robot.get("cell") or [0, 0]
        in_fire = bool(robot.get("in_fire"))

        items = obs.get("items") or []
        floor = [it for it in items
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.3]
        reachable = [it for it in floor if it.get("ticks_to_get") is not None]
        reach_val = sum((it.get("value") or 0.0) for it in reachable)
        total = obs.get("total_value") or self.rules.get("total_value") or 1.0
        try:
            total = float(total) or 1.0
        except Exception:
            total = 1.0

        # Program gives up: with an empty bag, thinking risks nothing banked.
        if proposed is None:
            if not bag and floor and health >= 40:
                return True
            return False

        if not isinstance(proposed, (list, tuple)) or not proposed:
            return False

        # Never stall while exposed.
        if in_fire or health < 60:
            return False
        if any(x is True for x in proposed[1:]):
            return False  # walks through fire: reviews show no gain
        home = obs.get("home") or {}
        if bag and home.get("ticks") is None:
            return False

        if self.used >= self.budget:
            return False
        if tick > self.tick_limit or share > self.share_limit:
            return False

        # Little left to choose between: no gain.
        if len(reachable) <= 2:
            return False
        if reach_val / total < 0.25:
            return False

        # Fire close to the robot while carrying: the wait may cost the bag.
        fd = self._fire_dist(obs, rcell)
        need = self.tt / 9.0 + 3
        if bag and fd < need:
            return False

        # Episode end estimate: avoid stalling when time is short.
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        if ticks_left < 3 * self.tt + 100:
            return False

        kind = proposed[0]
        if kind == "home":
            # Early banking while much reachable value remains is often a mistake.
            if len(reachable) >= 4 and reach_val >= max(6.0, 0.5 * bag_value):
                return True
            return False

        if kind == "get":
            # First decisions of the episode carry the largest gains.
            if self.calls == 0 or tick <= 5:
                return True
            if self.tt >= 40:
                return False
            if len(reachable) >= 4:
                return True
            return False

        return False
```