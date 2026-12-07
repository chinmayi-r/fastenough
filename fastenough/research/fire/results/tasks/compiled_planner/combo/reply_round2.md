The recorded games show these failures:
- **Repeated failed commands.** The planner reissued the same failing command dozens of times ("no route", "refused").
- **Bag lost to the door.** It went beyond the partition with a full bag or with a person, and the doorway shut behind it (rooms 105 and 108 scored 0).
- **Illegal person pickups.** It tried to help a person up with a non-empty bag, or to pick items while carrying one.
- **Health lost to door glass.** It walked over the glass in the doorway several times instead of sweeping it once.

What this program does differently:
- **Memory of failures.** Every failed command or item is skipped for 20 ticks. A guard against looping at the same tick makes it wait instead.
- **Door sweep.** The first time it needs to cross the partition, it sweeps one doorway cell. After that, ordinary glass-free routes go through the door.
- **Door risk is priced in.** Every trip into or out of the far half gets a trap probability from the alarm range, or the exact deadline once the alarm sounds. The expected loss (bag plus future harvest) is subtracted from the item's value.
- **People.** A person is fetched only with an empty bag; otherwise the robot banks first. Once a person is with the robot, it goes straight home.
- **Banking is need-driven, not after every pick.** It banks when the episode end gets close (500 ticks, a projected 50 % burn, or the deadline when the alarm ends the episode), when health is low, or when nothing else is worth fetching. Home routes fall back from fire-free to glass to through-fire.

```python
"""Program for the combo task (alarm + glass + people), robust to fire/glass/alarm/people subsets."""

from collections import deque


def _cell(c):
    return (int(c[0]), int(c[1]))


def _norm(x):
    if isinstance(x, list):
        return tuple(_norm(y) for y in x)
    if isinstance(x, tuple):
        return tuple(_norm(y) for y in x)
    return x


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.failed = {}
        self.item_fail = {}
        self.hist = []
        self.same_tick = 0
        self.last_tick = -1

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------
    def _is_failed(self, cmd, tick):
        key = _norm(cmd)
        t = self.failed.get(key)
        return t is not None and tick - t < 20

    @staticmethod
    def _bfs(sources, open_, blocked):
        dist = {}
        dq = deque()
        for s in sources:
            if s in open_ and s not in dist:
                dist[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            d = dist[c]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dx, c[1] + dy)
                if n in open_ and n not in dist and n not in blocked:
                    dist[n] = d + 1
                    dq.append(n)
        return dist

    @staticmethod
    def _reach_min(dist, c, open_):
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n in open_ and n in dist:
                    if best is None or dist[n] < best:
                        best = dist[n]
        return best

    def _home_cmd(self, obs, tick):
        home = obs.get("home") or {}
        g = obs.get("glass")
        opts = []
        if home.get("ticks") is not None:
            opts.append(("home",))
        if g:
            opts.append(("home", "glass"))
        opts.append(("home", True))
        if g:
            opts.append(("home", True, "glass"))
        opts.append(("home",))
        for c in opts:
            if not self._is_failed(c, tick):
                return c
        return ("home", True)

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs["tick"]
        if tick == self.last_tick:
            self.same_tick += 1
        else:
            self.same_tick = 0
            self.last_tick = tick

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done", True):
            self.failed[_norm(last)] = tick
            if last[0] == "get" and len(last) > 1:
                self.item_fail[last[1]] = tick

        bag = list(obs.get("bag") or [])
        bag_value = obs.get("bag_value") or 0.0

        if self.same_tick > 8:
            return ("wait", 3)

        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_ticks = costs.get("pick_ticks", 10)
        drop_ticks = costs.get("drop_ticks", 5)
        item_loss = costs.get("item_loss_per_tick", 0.02)
        health = obs.get("health", 100)
        ticks_left = obs.get("ticks_left", 500 - tick)

        g = obs["grid"]
        open_ = set(_cell(c) for c in g.get("open", []))
        burning = set(_cell(c) for c in g.get("burning", []))
        safe_from = g.get("safe_rows_from", 11)

        glass_info = obs.get("glass")
        glass = set(_cell(c) for c in glass_info.get("cells", [])) if glass_info else set()
        dmg = glass_info.get("damage", 15) if glass_info else 0
        sweep_ticks = glass_info.get("sweep_ticks", 6) if glass_info else 6

        al = obs.get("alarm")
        door_cells = [_cell(c) for c in al.get("door_cells", [])] if al else []
        prow = door_cells[0][1] if door_cells else 5
        door_shut = bool(al) and (bool(al.get("passed")) or al.get("door_open") is False)
        effect_end = bool(al) and al.get("effect") == "end"
        if door_shut:
            for d in door_cells:
                open_.discard(d)

        def far(c):
            return c[1] < prow

        people = obs.get("people")
        pids = set(people.get("ids") or []) if people else set()
        slow = people.get("slow", 2) if people else 1
        help_ticks = people.get("help_up_ticks", 20) if people else 20
        p_loss = people.get("loss_per_tick_in_fire", 0.05) if people else 0.05
        carrying_person = any(b in pids for b in bag)
        if people and people.get("with_robot") and not isinstance(people.get("with_robot"), bool):
            carrying_person = carrying_person or bool(people.get("with_robot"))
        elif people and people.get("with_robot") is True:
            carrying_person = True
        speed_now = slow if carrying_person else 1

        robot = obs["robot"]
        rc = _cell(robot["cell"])

        # --- trapped beyond a shut door: nothing can be banked
        if door_shut and not effect_end and far(rc):
            return None

        # --- distances
        safe_src = [c for c in open_ if c[1] >= safe_from and c not in burning]
        near_src = [c for c in open_ if c[1] > prow and c not in burning]
        d_safe = self._bfs(safe_src, open_, burning)
        d_safe_f = self._bfs(safe_src, open_, set())
        d_near = self._bfs(near_src, open_, burning)
        d_near_f = self._bfs(near_src, open_, set())

        def dist_to(dmain, dfire, c, reach=True):
            if reach:
                v = self._reach_min(dmain, c, open_)
                if v is None:
                    v = self._reach_min(dfire, c, open_)
                    v = v + 6 if v is not None else 40
            else:
                v = dmain.get(c)
                if v is None:
                    v = dfire.get(c)
                    v = v + 6 if v is not None else 40
            return v

        home = obs.get("home") or {}
        if home.get("ticks") is not None:
            home_est = home["ticks"]
        else:
            home_est = dist_to(d_safe, d_safe_f, rc, reach=False) * tpc * speed_now + drop_ticks + 10

        # --- burn projection
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        self.hist.append((tick, share))
        t_end = 10 ** 6
        old = None
        for (t0, s0) in self.hist:
            if t0 >= tick - 60:
                old = (t0, s0)
                break
        if old is not None and tick - old[0] >= 15:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 1e-6:
                t_end = tick + 0.85 * (end_share - share) / rate
        hard_end = min(tick + ticks_left, t_end)
        if al and effect_end and al.get("on") and al.get("deadline") is not None and not al.get("passed"):
            hard_end = min(hard_end, al["deadline"])

        # --- trap probability
        def trap(t_exp):
            if not al or al.get("passed") or t_exp is None:
                return 0.0
            if al.get("on") and al.get("deadline") is not None:
                return 1.0 if t_exp > al["deadline"] - 5 else 0.0
            lo = max(al.get("earliest", 100), tick + al.get("warning", 30) + 1)
            hi = al.get("latest", 300)
            if hi <= lo:
                return 1.0 if t_exp > lo - 5 else 0.0
            p = (t_exp + 5 - lo) / float(hi - lo)
            return max(0.0, min(1.0, p))

        items = obs.get("items") or []
        future_near = 0.5 * sum(
            it["value"] for it in items
            if it.get("where") == "floor" and it.get("value", 0) > 0 and not far(_cell(it["cell"]))
            and it["id"] not in pids)

        # --- carrying a person: go home now
        if carrying_person:
            return self._home_cmd(obs, tick)

        # --- urgent banking
        if bag:
            if tick + home_est >= hard_end - 12 or health < 30:
                return self._home_cmd(obs, tick)
            if al and effect_end and al.get("on") and not al.get("passed"):
                dl = al.get("deadline")
                if dl is not None and tick + home_est >= dl - 15:
                    return self._home_cmd(obs, tick)

        # --- door glass needing a sweep
        door_glass = [d for d in door_cells if d in glass]
        need_door_sweep = bool(door_cells) and len(door_glass) == len(door_cells) and not door_shut
        door_target = None
        if need_door_sweep:
            cand = [d for d in door_glass if d not in burning
                    and not self._is_failed(("clear", d), tick)]
            if cand:
                door_target = min(cand, key=lambda d: abs(d[0] - rc[0]) + abs(d[1] - rc[1]))

        rf = far(rc)
        near_robot_ticks = dist_to(d_near, d_near_f, rc, reach=False) * tpc * speed_now

        best = None
        for it in items:
            if it.get("where") != "floor" or it.get("value", 0) <= 0:
                continue
            k = it["id"]
            if k in self.item_fail and tick - self.item_fail[k] < 20:
                continue
            ic = _cell(it["cell"])
            is_p = it.get("kind") == "person" or k in pids
            if door_shut and far(ic) != rf:
                continue
            delay = 0
            if is_p and bag:
                delay = home_est + 5
            pt = help_ticks if is_p else pick_ticks
            mode = None
            hp_cost = 0
            cost = None
            if it.get("ticks_to_get") is not None:
                cost = it["ticks_to_get"]
                mode = "plain"
            else:
                og = it.get("over_glass")
                if og and og.get("cells_away") is not None:
                    pieces = og.get("pieces") or 0
                    hp_cost = pieces * dmg
                    cost = og["cells_away"] * tpc + pt
                    mode = "glass"
            if mode is None:
                continue
            if mode == "glass" and door_target is not None and far(ic) != rf:
                mode = "door"
                cost += sweep_ticks + 4
                hp_cost = max(0, hp_cost - dmg)
            if health - hp_cost < 35:
                continue
            sp_after = slow if is_p else 1
            value = it["value"]
            if it.get("burning"):
                r = it.get("start", value) * (p_loss if is_p else item_loss)
                value = max(0.0, value - r * (cost + delay))
            if value <= 0.05:
                continue
            t_pick = tick + delay + cost
            home_from = dist_to(d_safe, d_safe_f, ic) * tpc * sp_after + drop_ticks
            t_bank = t_pick + home_from
            if t_bank > hard_end - 8:
                continue
            P = 0.0
            loss = 0.0
            if al and not al.get("passed"):
                if effect_end:
                    P = trap(t_bank)
                    loss = bag_value if delay == 0 else 0.0
                else:
                    if far(ic):
                        t_exp = t_pick + dist_to(d_near, d_near_f, ic) * tpc * sp_after
                    elif rf:
                        t_exp = tick + near_robot_ticks
                    else:
                        t_exp = None
                    P = trap(t_exp)
                    loss = (bag_value if delay == 0 else 0.0) + future_near
            if P >= 0.5:
                continue
            gain = (1.0 - P) * value - P * loss
            if gain <= 0:
                continue
            score = gain / float(cost + delay + 5)
            if best is None or score > best[0]:
                best = (score, k, mode, delay, P, is_p)

        if best is not None:
            score, k, mode, delay, P, is_p = best
            if is_p and bag:
                return self._home_cmd(obs, tick)
            if bag and not rf and P * bag_value >= 1.0:
                return self._home_cmd(obs, tick)
            if mode == "door" and door_target is not None:
                cmd = ("clear", door_target)
                if not self._is_failed(cmd, tick):
                    return cmd
                mode = "glass"
            if mode == "plain":
                cmd = ("get", k)
            else:
                cmd = ("get", k, "glass")
            if not self._is_failed(cmd, tick):
                return cmd
            alt = ("get", k, "glass") if mode == "plain" else ("get", k)
            if not self._is_failed(alt, tick):
                return alt
            self.item_fail[k] = tick

        if bag:
            return self._home_cmd(obs, tick)

        # --- nothing to do with an empty bag
        pending = False
        for it in items:
            if it.get("where") != "floor" or it.get("value", 0) <= 0:
                continue
            k = it["id"]
            has_route = it.get("ticks_to_get") is not None or (
                it.get("over_glass") and it["over_glass"].get("cells_away") is not None)
            if has_route and k in self.item_fail and tick - self.item_fail[k] < 20:
                pending = True
        if not pending or ticks_left < 20:
            return None
        if not robot.get("in_safe"):
            d_rob = self._bfs([rc], open_, burning)
            sc = [c for c in safe_src if c in d_rob]
            if sc:
                tgt = min(sc, key=lambda c: d_rob[c])
                cmd = ("go", tgt)
                if not self._is_failed(cmd, tick):
                    return cmd
        return ("wait", 10)
```