The recorded games show four patterns:
- **Batching works.** The planner rarely banks after each pick. It gathers everything reachable, then walks home once. Banking early (room 103) left 8-value items to the fire.
- **The flood makes walks slow.** Real walk times ran up to twice the quoted `ticks_to_get` (125 against 76, 220 against 120). Trips that would end after the 500-tick cap, or that fetch near-worthless items, need a margin.
- **The bag is lost by crossing fire while carrying.** In room 106 the robot kept collecting at 60 health, crossed fire again with a full bag and died with 10.2 in it.
- **Fire crossings with an empty bag after banking were cheap and paid off** (room 105). They risk nothing that is banked.

What the program does differently:
- It ranks items by value at arrival per tick. That value counts the burn and water drain on the way.
- It allows a trip only if the walk there (×1.6) plus a cautious estimate of the wading walk home fits in the ticks left.
- It banks when nothing worthwhile is reachable, when time or the 50 % burn limit draws near, when health falls, or when the fire-free way home closes. Only then does it cross fire, and only to go home.
- With an empty bag and health of at least 70, it may cross fire for a worthwhile item it cannot reach otherwise, then goes straight home. It waits in the safe strip instead of quitting while value remains.

```python
"""Flood-task program: batch picks, time-aware trips, fire only with an empty bag or to get home."""


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()        # items whose fire-free get failed (cleared after banking)
        self.fire_tried = set()  # items already tried through fire
        self.home_fire_failed = False

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------
    def _home_est(self, cell, wading_factor):
        j = cell[1]
        cells = max(0, 11 - j)
        return cells * 4.0 * wading_factor + 5.0

    def _decide(self, obs):
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "get":
                if len(last) >= 3 and last[2] is True:
                    self.fire_tried.add(last[1])
                else:
                    self.skip.add(last[1])
            elif last[0] == "home":
                if len(last) >= 2 and last[1] is True:
                    self.home_fire_failed = True
        if last is not None and last[0] == "home" and result is not None and result.get("done"):
            self.skip = set()

        if obs.get("job"):
            return ("wait", 1)

        ticks_left = obs.get("ticks_left") or 0
        health = obs.get("health") or 0
        burning_share = obs.get("burning_share") or 0.0
        end_share = obs.get("end_share") or 0.5
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        robot = obs.get("robot") or {}
        rcell = robot.get("cell") or [0, 0]
        costs = obs.get("costs") or {}
        burn_loss = costs.get("item_loss_per_tick", 0.02)
        flood = obs.get("flood")
        water_loss = 0.0
        slow = 1.0
        if flood:
            water_loss = flood.get("item_loss_per_tick", 0.01) or 0.0
            slow = flood.get("slow", 2.0) or 2.0
        wade = 1.0 + 0.5 * (slow - 1.0) if flood else 1.0
        total = obs.get("total_value") or 1.0

        # ---------------- carrying something ----------------
        if bag:
            if home_ticks is None:
                if self.home_fire_failed:
                    return None
                return ("home", True)
            # must bank now?
            margin = home_ticks * 1.6 + 15
            if ticks_left <= margin:
                return ("home",)
            if burning_share >= end_share - 0.12:
                return ("home",)
            if health < 50 or robot.get("in_fire"):
                return ("home",)

        cands = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it.get("kind") == "person":
                continue
            if it["id"] in self.skip:
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None or it.get("value", 0) <= 0:
                continue
            start = it.get("start", it["value"])
            rate = 0.0
            if it.get("burning"):
                rate += burn_loss * start
            if it.get("in_water"):
                rate += water_loss * start
            v_eff = it["value"] - rate * ttg
            if v_eff < 0.3 and v_eff < 0.04 * total:
                continue
            # time check: there and back home with margin
            need = ttg * 1.6 + self._home_est(it["cell"], wade) * 1.4 + 10
            if need > ticks_left:
                continue
            # with a bag, trips must not risk the load too much
            if bag and burning_share >= end_share - 0.18 and ttg > 30:
                continue
            score = v_eff / (ttg + 12.0)
            cands.append((score, v_eff, -ttg, it["id"]))

        if cands:
            cands.sort(reverse=True)
            return ("get", cands[0][3])

        if bag:
            return ("home",)

        # ---------------- empty bag: maybe a fire crossing ----------------
        if health >= 70 and ticks_left > 120 and burning_share < end_share - 0.12:
            best = None
            for it in obs.get("items", []):
                if it.get("where") != "floor" or it.get("kind") == "person":
                    continue
                if it["id"] in self.fire_tried:
                    continue
                v = it.get("value", 0)
                if it.get("burning"):
                    v -= burn_loss * it.get("start", v) * 30
                if v < 2.0 and v < 0.08 * total:
                    continue
                d = abs(it["cell"][0] - rcell[0]) + abs(it["cell"][1] - rcell[1])
                need = d * 4 * wade * 1.5 + self._home_est(it["cell"], wade) * 1.5 + 20
                if need > ticks_left:
                    continue
                key = (v / (d + 5.0), v)
                if best is None or key > best[0]:
                    best = (key, it["id"])
            if best is not None:
                return ("get", best[1], True)

        # nothing to do now: wait safely while value may become reachable
        remaining = any(
            it.get("where") == "floor" and it.get("value", 0) > 0.2
            for it in obs.get("items", [])
        )
        if remaining and ticks_left > 80:
            if robot.get("in_fire") or not robot.get("in_safe"):
                if home_ticks is not None:
                    return ("go", self._safe_cell(obs, rcell))
            return ("wait", 20)
        return None

    def _safe_cell(self, obs, rcell):
        grid = obs.get("grid") or {}
        rows_from = grid.get("safe_rows_from", 11)
        best = None
        for c in grid.get("open", []):
            if c[1] >= rows_from:
                d = abs(c[0] - rcell[0]) + abs(c[1] - rcell[1])
                if best is None or d < best[0]:
                    best = (d, (c[0], c[1]))
        if best is None:
            return (rcell[0], rcell[1])
        return best[1]
```