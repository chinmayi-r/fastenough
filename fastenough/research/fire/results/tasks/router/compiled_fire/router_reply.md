**What the reviews show**
- The first decision (tick 0) pays most: about +0.17 on average across rooms, often +0.2 to +0.4.
- Large gains need most of the room's value still on the floor, early on (tick under about 130), with under about 15 % burning.
- Late decisions gain about 0: few items left, a small bag, or the planner agrees with the program.
- The planner beats the program mainly on ordering: near or vulnerable items first, and grabbing more before banking.
- Thinking means standing still. That is fatal in fire (2 health per tick), risky with a full bag near the fire, and wasted when time is short.
- So the router thinks only early, only while much value is at stake, and only when the fire is far enough away.
- It keeps a per-episode budget of thinks: tighter when `think_ticks` is 50 than when it is 15.

```python
from collections import deque


class Router:
    def __init__(self, rules):
        self.rules = rules or {}
        try:
            self.tt = int(self.rules.get("think_ticks", 15) or 15)
        except Exception:
            self.tt = 15
        if self.tt <= 20:
            self.budget = 5
            self.min_frac = 0.30
            self.max_tick = 200
        else:
            self.budget = 2
            self.min_frac = 0.50
            self.max_tick = 140
        self.used = 0
        self.fs = 9.0  # rough ticks per cell of fire advance

    def think(self, obs, proposed):
        try:
            return self._think(obs, proposed)
        except Exception:
            return False

    def _fire_dist(self, obs, rc):
        grid = obs.get("grid") or {}
        burning = [tuple(c) for c in (grid.get("burning") or [])]
        if not burning:
            return 99
        open_cells = set(tuple(c) for c in (grid.get("open") or []))
        open_cells |= set(burning)
        seen = {}
        dq = deque()
        for c in burning:
            seen[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            if c == rc:
                return seen[c]
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in seen:
                    seen[n] = seen[c] + 1
                    dq.append(n)
        return seen.get(rc, 99)

    def _think(self, obs, proposed):
        if self.used >= self.budget:
            return False
        tick = obs.get("tick", 0) or 0
        if tick > self.max_tick:
            return False

        robot = obs.get("robot") or {}
        if robot.get("in_fire"):
            return False
        health = obs.get("health", 100) or 0
        if health < 60:
            return False

        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        if share > 0.3 * end_share * 2 * 0.5 + 0.1:  # about 0.15 to 0.2
            return False

        total = obs.get("total_value") or self.rules.get("total_value") or 0.0
        if not total:
            return False
        items = obs.get("items") or []
        floor_val = 0.0
        n_floor = 0
        for it in items:
            if it.get("where") == "floor" and (it.get("value") or 0) > 1e-6:
                floor_val += it.get("value") or 0.0
                n_floor += 1
        frac = floor_val / float(total)
        if n_floor < 2:
            return False

        # Always worth a look at the very first decision.
        first = (tick == 0)
        if not first and frac < self.min_frac:
            return False

        ticks_left = obs.get("ticks_left")
        if ticks_left is None:
            ticks_left = 500 - tick
        home = obs.get("home") or {}
        ht = home.get("ticks")
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0

        if ticks_left < self.tt + (ht or 40) + 60:
            return False

        rc = tuple(robot.get("cell") or (0, 0))
        fd = self._fire_dist(obs, rc)
        # Standing still must not let the fire reach the robot.
        if fd * self.fs < self.tt + 10 and not first:
            return False

        # With a bag, standing still risks the way home.
        if bag and not first:
            if ht is not None and fd * self.fs < self.tt + ht + 10:
                return False
            if bag_value / float(total) > 0.4 and self.tt > 20:
                return False

        # A stop proposed while value remains is worth checking.
        if proposed is None:
            if frac >= 0.2 and fd * self.fs > self.tt + 10:
                self.used += 1
                return True
            return False

        self.used += 1
        return True
```