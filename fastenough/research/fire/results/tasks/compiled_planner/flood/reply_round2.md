The recorded games point to these changes:

- **Endless loop, room 119.** The old program sent `go (7,11)` more than 200 times and died standing in fire. It aimed for the nearest safe cell, which was its own burning cell. Now waiting means stepping to a safe cell that is not burning and is away from the fire. A failed `go` is never repeated; the fallback is a fire-crossing `go`, then a wait.
- **Batching.** The planner nearly always fills the bag and banks once, so batching stays. Value per tick is still the main rule.
- **Urgent items first.** Items that are burning, in water, or next to fire get a bonus, so they are picked before they are lost or cut off.
- **Time home from an item.** The estimate now uses the real `home.ticks`, not just the row count, so the partition detour and wading are counted.
- **Fire crossings.** They stay empty-bag only (cheap at the end). A carried bag is still taken home through fire if no clear route exists.
- **Low health.** With health under 40, the bag is banked at once and no new fire crossing is started.
- **No-op guard.** A command that made no progress is never sent again, to avoid wasted ticks or loops.

```python
"""Flood-task program, round 2: batch picks, urgency-aware choice, safe waiting that never loops."""


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()          # items whose fire-free get failed (cleared after banking)
        self.fire_tried = set()    # items already tried through fire
        self.home_fire_failed = False
        self.go_failed = set()     # (cell, fire) go targets that failed
        self.waits_in_row = 0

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
    @staticmethod
    def _cheb(a, b):
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    def _fire_dist(self, cell, burning):
        best = 99
        for b in burning:
            d = max(abs(b[0] - cell[0]), abs(b[1] - cell[1]))
            if d < best:
                best = d
                if best == 0:
                    break
        return best

    def _home_from(self, cell, ttg, home_ticks, wade):
        rows = max(0, 11 - cell[1])
        est = rows * 4.0 * wade + 5.0
        if cell[1] <= 4:
            est += 8.0 * wade  # detour through the doorway
        if home_ticks is not None and ttg is not None:
            est = max(est, home_ticks - ttg + 10.0)
        return est

    def _decide(self, obs):
        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "get" and len(last) >= 2:
                if len(last) >= 3 and last[2] is True:
                    self.fire_tried.add(last[1])
                else:
                    self.skip.add(last[1])
            elif last[0] == "home":
                if len(last) >= 2 and last[1] is True:
                    self.home_fire_failed = True
            elif last[0] == "go" and len(last) >= 2:
                try:
                    tgt = (int(last[1][0]), int(last[1][1]))
                    self.go_failed.add((tgt, len(last) >= 3 and last[2] is True))
                except Exception:
                    pass
        if last is not None and last[0] == "home" and result is not None and result.get("done"):
            self.skip = set()
            self.home_fire_failed = False
        if last is not None and last[0] != "wait":
            self.waits_in_row = 0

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
        grid = obs.get("grid") or {}
        burning = [tuple(c) for c in (grid.get("burning") or [])]
        flood = obs.get("flood")
        water_loss, slow = 0.0, 1.0
        if flood:
            water_loss = flood.get("item_loss_per_tick", 0.01) or 0.0
            slow = flood.get("slow", 2.0) or 2.0
        wade = 1.0 + 0.5 * (slow - 1.0) if flood else 1.0
        total = obs.get("total_value") or 1.0
        bag_value = obs.get("bag_value") or 0.0

        # ---------------- carrying something: must we bank now? ----------------
        if bag:
            if home_ticks is None:
                if self.home_fire_failed:
                    return None
                return ("home", True)
            margin = home_ticks * 1.6 + 15
            if ticks_left <= margin:
                return ("home",)
            if burning_share >= end_share - 0.12:
                return ("home",)
            if health < 40 or robot.get("in_fire"):
                return ("home",)

        # ---------------- fire-free candidates ----------------
        cands = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it.get("kind") == "person":
                continue
            if it["id"] in self.skip:
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None or (it.get("value") or 0) <= 0:
                continue
            start = it.get("start", it["value"]) or it["value"]
            rate = 0.0
            if it.get("burning"):
                rate += burn_loss * start
            if it.get("in_water"):
                rate += water_loss * start
            v_eff = it["value"] - rate * ttg
            if v_eff <= 0.05 or (v_eff < 0.3 and v_eff < 0.04 * total):
                continue
            home_est = self._home_from(it["cell"], ttg, home_ticks, wade)
            need = ttg * 1.5 + home_est * 1.4 + 10
            if need > ticks_left:
                continue
            if bag and burning_share >= end_share - 0.18 and ttg > 30:
                continue
            # urgency: value that would be lost by waiting, and risk of being cut off
            bonus = min(v_eff, rate * 30.0)
            if not it.get("burning"):
                fd = self._fire_dist(it["cell"], burning)
                if fd <= 2:
                    bonus += 0.25 * v_eff
                elif fd <= 4:
                    bonus += 0.1 * v_eff
            score = (v_eff + bonus) / (ttg + 12.0)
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
                v = it.get("value") or 0
                if it.get("burning"):
                    v -= burn_loss * (it.get("start") or v) * 30
                if v < 2.0 and v < 0.08 * total:
                    continue
                d = abs(it["cell"][0] - rcell[0]) + abs(it["cell"][1] - rcell[1])
                need = d * 4 * wade * 1.5 + self._home_from(it["cell"], None, None, wade) * 1.5 + 20
                if need > ticks_left:
                    continue
                key = (v / (d + 5.0), v)
                if best is None or key > best[0]:
                    best = (key, it["id"])
            if best is not None:
                return ("get", best[1], True)

        # ---------------- nothing to do: stand somewhere safe ----------------
        remaining = any(
            it.get("where") == "floor" and (it.get("value") or 0) > 0.2
            for it in obs.get("items", [])
        )
        if not remaining or ticks_left <= 20:
            if robot.get("in_fire"):
                mv = self._safe_move(obs, rcell, burning)
                if mv is not None:
                    return mv
            return None

        here_ok = (robot.get("in_safe") and not robot.get("in_fire")
                   and self._fire_dist(rcell, burning) >= 2)
        if not here_ok:
            mv = self._safe_move(obs, rcell, burning)
            if mv is not None:
                return mv
        self.waits_in_row += 1
        return ("wait", 20)

    def _safe_move(self, obs, rcell, burning):
        grid = obs.get("grid") or {}
        rows_from = grid.get("safe_rows_from", 11)
        bset = set(burning)
        here = (int(rcell[0]), int(rcell[1]))
        options = []
        for c in grid.get("open", []):
            cc = (int(c[0]), int(c[1]))
            if cc[1] < rows_from or cc in bset or cc == here:
                continue
            fd = min(self._fire_dist(cc, burning), 6)
            d = abs(cc[0] - here[0]) + abs(cc[1] - here[1])
            options.append((fd * 3.0 - d, cc))
        options.sort(key=lambda t: (-t[0], t[1]))
        for _, cc in options[:12]:
            if (cc, False) not in self.go_failed:
                return ("go", cc)
        for _, cc in options[:12]:
            if (cc, True) not in self.go_failed:
                return ("go", cc, True)
        return None
```