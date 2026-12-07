The recorded games and last round's scores point to these changes:

- **Fire fetches.** Room 111 died on an empty-bag `get … True` that crossed too much fire. The program now runs its own fewest-fire-cells search, both to the item and from the item back home. It crosses fire only if health covers about 12 per burning cell, plus margin.
- **Late banking.** Rooms 113, 119 and 111 learned too late that the way home had closed and paid for it in health. Before each extra pick with a loaded bag, the program grows the fire by its measured spread speed. If the route home from that item would then close, it banks first.
- **Distances.** Home, door and item distances now come from a fire-free search on the real grid, not straight-line guesses. Door timing and the 50 % burn limit use them.
- **Doomed items.** Like the planner, it fetches early the items about to be lost: those next to fire, and those beyond the partition while the doorway can still shut.
- **Glass homes.** A bag whose only way home crosses glass uses `("home", "glass")` directly. It no longer falls through to fire variants.
- **Stopping.** When nothing is left it stops, instead of waiting where fire can reach it (room 107 lost health that way). Repeated zero-tick failures also end it.

```python
"""Lockdown program, round 2: alarm (+ glass, people); multi-item trips with deadline-aware
feasibility, grid searches for real distances, fire-growth risk check before extra picks,
and health-budgeted fire crossings."""

import math
import heapq
from collections import deque

DOOR_ROW = 5
NB8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _neigh(c, open_set):
    i, j = c
    for di, dj in NB8:
        n = (i + di, j + dj)
        if n not in open_set:
            continue
        if di and dj and ((i + di, j) not in open_set or (i, j + dj) not in open_set):
            continue
        yield n


def _bfs(sources, open_set, blocked):
    dist = {}
    q = deque()
    for s in sources:
        if s in open_set and s not in dist:
            dist[s] = 0
            q.append(s)
    while q:
        c = q.popleft()
        d = dist[c] + 1
        for n in _neigh(c, open_set):
            if n in dist or n in blocked:
                continue
            dist[n] = d
            q.append(n)
    return dist


def _reach_safe(starts, open_set, blocked, safe_from):
    seen = set()
    q = deque()
    for s in starts:
        if s in open_set and s not in seen:
            seen.add(s)
            q.append(s)
    while q:
        c = q.popleft()
        if c[1] >= safe_from and c not in blocked:
            return True
        for n in _neigh(c, open_set):
            if n in seen or n in blocked:
                continue
            seen.add(n)
            q.append(n)
    return False


def _fire_path(starts, goals, open_set, burning):
    """Fewest burning cells entered, then fewest steps. Returns (fire, steps) or None."""
    best = {}
    h = []
    for s in starts:
        if s in open_set:
            best[s] = 0
            h.append((0, s))
    heapq.heapify(h)
    while h:
        cost, c = heapq.heappop(h)
        if cost > best.get(c, 10 ** 9):
            continue
        if c in goals:
            return cost // 1000, cost % 1000
        for n in _neigh(c, open_set):
            nc = cost + 1 + (1000 if n in burning else 0)
            if nc < best.get(n, 10 ** 9):
                best[n] = nc
                heapq.heappush(h, (nc, n))
    return None


def _dilate(burning, r, open_set):
    if r <= 0:
        return set(burning)
    out = set()
    for (i, j) in burning:
        for di in range(-r, r + 1):
            rem = r - abs(di)
            for dj in range(-rem, rem + 1):
                n = (i + di, j + dj)
                if n in open_set:
                    out.add(n)
        out.add((i, j))
    return out


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = {}
        self.glass_skip = {}
        self.fire_skip = set()
        self.home_tried = set()
        self.cleared = False
        self.must_home = False
        self.t0 = None
        self.s0 = None
        self.zero_fail = 0
        self.waits = 0

    def decide(self, obs):
        try:
            res = obs.get("last_result")
            if res is not None and not res.get("done") and (res.get("ticks") or 0) == 0:
                self.zero_fail += 1
            else:
                self.zero_fail = 0
            if self.zero_fail >= 6:
                return None
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.zero_fail < 3:
                    return ("home",)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        tl = obs.get("ticks_left", 500) or 0
        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4) or 4
        pick = costs.get("pick_ticks", 10) or 10
        dropt = costs.get("drop_ticks", 5) or 5
        loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        health = obs.get("health", 100) or 0
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or [0, 0])
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0
        total_value = obs.get("total_value", 1) or 1
        grid = obs.get("grid") or {}
        safe_from = grid.get("safe_rows_from", 11)
        open_cells = grid.get("open") or []
        open_set = set(tuple(c) for c in open_cells)
        open_set.add(rc)
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        glass = obs.get("glass")
        last, res = obs.get("last_command"), obs.get("last_result")

        # ---- learn from the last command
        if last and res is not None:
            kind = last[0]
            extra = list(last[2:]) if len(last) > 2 else []
            if not res.get("done"):
                if kind == "get" and len(last) > 1:
                    k = last[1]
                    if any(x is True for x in extra):
                        self.fire_skip.add(k)
                    elif "glass" in extra:
                        self.glass_skip[k] = tick
                    else:
                        self.skip[k] = tick
                elif kind == "home":
                    self.home_tried.add(tuple(last))
                elif kind == "clear":
                    self.cleared = True
            else:
                if kind == "home":
                    self.home_tried = set()
                    self.must_home = False
                elif kind == "get" and any(x is True for x in list(last[1:])):
                    if bag:
                        self.must_home = True
        if not bag:
            self.must_home = False

        # ---- fire growth: episode end and front speed
        share = obs.get("burning_share", 0) or 0
        end_share = obs.get("end_share", 0.5) or 0.5
        if self.t0 is None and share > 0:
            self.t0, self.s0 = tick, share
        fire_left = 10 ** 6
        if self.t0 is not None and tick > self.t0 and share > self.s0:
            rate = (share - self.s0) / float(tick - self.t0)
            if rate > 0:
                fire_left = (end_share - share) / rate * 0.8
        hard = min(tl, fire_left)
        nb = len(burning)
        S = 35.0
        if nb > 0 and tick > 0:
            r_eff = (math.sqrt(nb) - 1.0) / 2.0
            if r_eff >= 0.5:
                S = tick / r_eff
        S = max(15.0, min(50.0, S)) * 0.8

        # ---- alarm / door
        alarm = obs.get("alarm")
        door_cells = []
        door_open = True
        T_door = None
        if alarm:
            door_cells = [tuple(c) for c in (alarm.get("door_cells") or [])]
            door_open = bool(alarm.get("door_open", True)) and not alarm.get("passed")
            effect_end = alarm.get("effect") == "end"
            if door_open:
                if alarm.get("on") and alarm.get("ticks_to_deadline") is not None:
                    T_door = alarm["ticks_to_deadline"]
                else:
                    e = alarm.get("earliest") or 0
                    w = alarm.get("warning") or 0
                    T_door = max(e, tick + w) - tick
                if effect_end:
                    hard = min(hard, T_door)
        if not door_cells:
            door_cells = [c for c in open_set if c[1] == DOOR_ROW]
        door_row = door_cells[0][1] if door_cells else DOOR_ROW
        if alarm and not door_open:
            for d in door_cells:
                if d != rc:
                    open_set.discard(d)

        def is_far(c):
            return c[1] < door_row

        # ---- grid distances (fire-free)
        safe_src = [c for c in open_set if c[1] >= safe_from and c not in burning]
        dist_home = _bfs(safe_src, open_set, burning)
        dist_door = _bfs([d for d in door_cells if d in open_set], open_set, burning) if door_cells else {}

        def reach_cells(c):
            c = tuple(c)
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_set:
                        out.append(n)
            return out

        def to_door(c):
            if not door_cells:
                return 0
            c = tuple(c)
            if c in dist_door:
                return (dist_door[c] + 1) * tpc
            return (min(_cheb(c, d) for d in door_cells) + 1) * tpc

        def home_est(c):
            if is_far(c) and door_cells:
                return to_door(c) + max(0, safe_from - door_row - 1) * tpc + dropt
            return max(0, safe_from - c[1]) * tpc + dropt

        def home_from(cells):
            ds = [dist_home[x] for x in cells if x in dist_home]
            if not ds:
                return None
            return min(ds) * tpc + dropt

        def door_ok(c, t_get, slow=1.0):
            if T_door is None or not door_cells:
                return True
            m = 10
            if is_far(c):
                return t_get + to_door(c) * slow + m <= T_door
            if is_far(rc):
                return t_get + m <= T_door
            return True

        home_over_glass = glass.get("home_over_glass") if glass else None
        home_avail = home_t is not None or (glass is not None and home_over_glass is not None)

        def go_home():
            if home_t is not None:
                return ("home",)
            variants = []
            if glass and home_over_glass is not None:
                variants.append(("home", "glass"))
            variants.append(("home",))
            if glass and ("home", "glass") not in variants:
                variants.append(("home", "glass"))
            variants.append(("home", True))
            if glass:
                variants.append(("home", True, "glass"))
            for v in variants:
                if v not in self.home_tried:
                    return v
            return None

        # trapped beyond a shut door: nothing more can be banked
        if alarm and not door_open and is_far(rc):
            return None

        # ---- people
        people = obs.get("people") or {}
        person_ids = set(people.get("ids") or [])
        pslow = people.get("slow") or 1.0
        help_t = people.get("help_up_ticks") or 0
        carrying_person = bool(people.get("with_robot")) or any(b in person_ids for b in bag)
        if carrying_person or (bag and self.must_home):
            return go_home()
        if bag and not home_avail:
            return go_home()

        ref = home_t if home_t is not None else home_from([rc])
        if ref is None:
            ref = home_est(rc)

        # ---- candidates
        items = obs.get("items") or []
        cands = []
        person_cands = []
        for it in items:
            if it.get("where") != "floor":
                continue
            k = it.get("id")
            val = it.get("value") or 0
            if val <= 0.05:
                continue
            c = tuple(it.get("cell") or [0, 0])
            is_person = it.get("kind") == "person" or k in person_ids
            mode = None
            tget = None
            pen = 0.0
            if it.get("ticks_to_get") is not None and tick - self.skip.get(k, -999) >= 30:
                tget = it["ticks_to_get"]
                mode = "plain"
            else:
                og = it.get("over_glass")
                if og and glass and og.get("cells_away") is not None and tick - self.glass_skip.get(k, -999) >= 30:
                    dmg = (glass.get("damage") or 0) * (og.get("pieces") or 1)
                    if health - dmg >= 40:
                        tget = og["cells_away"] * tpc + pick
                        pen = dmg * 0.5
                        mode = "glass"
            if tget is None:
                continue
            s = pslow if is_person else 1.0
            if is_person:
                tget += help_t
            rcells = reach_cells(c)
            back0 = home_from(rcells)
            no_home = back0 is None
            back = (back0 if back0 is not None else home_est(c) * 1.3) * s
            if tget + back + 15 > hard:
                continue
            if not door_ok(c, tget, s):
                continue
            arrive = val
            if it.get("burning"):
                arrive = val - loss * (it.get("start") or val) * tget
            if arrive <= 0.05:
                continue
            detour = max(0, back - ref)
            score = arrive / (tget + 0.5 * detour + pen + 5.0)
            if T_door is not None and is_far(c):
                score *= 1.5
            if it.get("burning"):
                score *= 1.3
            elif burning:
                dfire = min(_cheb(c, b) for b in burning)
                if dfire <= 2:
                    score *= 1.25
            risky = False
            if bag and not is_person:
                r = min(3, int((tget + 0.5 * back) / S + 0.5))
                blocked = _dilate(burning, r, open_set)
                if no_home or not _reach_safe(rcells, open_set, blocked, safe_from):
                    risky = True
                    if bag_value >= arrive:
                        score *= 0.5
            entry = (score, -tget, k, mode, arrive, risky)
            if is_person:
                person_cands.append(entry)
            else:
                cands.append(entry)

        def cmd_for(e):
            if e[3] == "glass":
                return ("get", e[2], "glass")
            return ("get", e[2])

        if person_cands:
            if bag:
                h = go_home()
                if h is not None:
                    return h
            else:
                return cmd_for(max(person_cands))

        # ---- sweep one doorway cell once if far items need glass
        if glass and not self.cleared and door_open and not is_far(rc) and not bag:
            need = any(it.get("where") == "floor" and is_far(it.get("cell") or [0, 9])
                       and it.get("ticks_to_get") is None and it.get("over_glass")
                       and (it.get("value") or 0) >= 1 for it in items)
            sw = glass.get("sweep_ticks") or 0
            gcells = [tuple(c) for c in (glass.get("cells") or []) if c[1] == door_row]
            if need and gcells and sw <= 40 and (glass.get("damage") or 0) >= 4 \
                    and (T_door is None or T_door > 80) and hard > 120:
                self.cleared = True
                g = min(gcells, key=lambda d: _cheb(d, rc))
                return ("clear", (g[0], g[1]))

        if cands:
            best = max(cands)
            if bag and best[5] and bag_value >= 0.7 * best[4]:
                h = go_home()
                if h is not None:
                    return h
            if bag and home_avail:
                r = min(3, int(ref / S + 0.5))
                if r >= 1:
                    blocked = _dilate(burning, r, open_set)
                    if not _reach_safe([rc], open_set, blocked, safe_from) and bag_value >= best[4]:
                        h = go_home()
                        if h is not None:
                            return h
            return cmd_for(best)

        # ---- nothing worth a fire-free trip
        if bag:
            return go_home()

        # leave the far side before the door shuts
        if T_door is not None and is_far(rc) and door_cells:
            if (alarm and alarm.get("on")) or T_door < to_door(rc) + 30:
                near = [c for c in open_set if c[1] == door_row + 1 and c not in burning]
                if near:
                    tgt = min(near, key=lambda c: _cheb(c, rc))
                    return ("go", (tgt[0], tgt[1]))

        # ---- through fire, empty bag only, health-budgeted
        if health >= 45 and share < 0.42:
            safe_goals = set(c for c in open_set if c[1] >= safe_from)
            best = None
            per_fire = tpc * hloss * 1.5
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it.get("id")
                if k in self.fire_skip or k in person_ids or it.get("kind") == "person":
                    continue
                val = it.get("value") or 0
                if val < 1.5:
                    continue
                c = tuple(it.get("cell") or [0, 0])
                if alarm and not door_open and is_far(c) != is_far(rc):
                    continue
                rcells = reach_cells(c)
                if not rcells:
                    continue
                p1 = _fire_path([rc], set(rcells), open_set, burning)
                if p1 is None:
                    continue
                p2 = _fire_path(rcells, safe_goals, open_set, burning)
                if p2 is None:
                    continue
                fires = p1[0] + p2[0]
                need = per_fire * fires + 20
                crosses = is_far(c) != is_far(rc) or is_far(c)
                if glass and crosses:
                    need += (glass.get("damage") or 0) * 2
                if health < need:
                    continue
                t = p1[1] * tpc + pick
                tt = t + p2[1] * tpc + dropt
                if tt + 25 > hard:
                    continue
                if not door_ok(c, t):
                    continue
                if it.get("burning"):
                    val = val - loss * (it.get("start") or val) * t
                    if val < 1.0:
                        continue
                sc = val / (tt + 5.0 + 3.0 * fires)
                if best is None or sc > best[0]:
                    best = (sc, k, c)
            if best is not None:
                k, c = best[1], best[2]
                if glass and (is_far(c) != is_far(rc) or is_far(c)):
                    return ("get", k, True, "glass")
                return ("get", k, True)

        # items briefly blocked may reopen: wait a little, out of fire
        recent = any(it.get("where") == "floor" and (it.get("value") or 0) > 0.5
                     and tick - self.skip.get(it.get("id"), -999) < 30 for it in items)
        if recent and not robot.get("in_fire") and self.waits < 4 and tl > 60:
            self.waits += 1
            return ("wait", 10)
        return None
```