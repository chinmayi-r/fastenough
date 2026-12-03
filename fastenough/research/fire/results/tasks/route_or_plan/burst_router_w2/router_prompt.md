# The API the program and the router see

# The program API for the fire task, version 1

This is what a program-writer reads before writing a program that plays the fire task with no model call.
Everything here is backed by `firelab/interface.py` (the observation and the commands) and `firelab/programs.py`
(the loader and the runner). The worked example is `firelab/examples/reflex_program.py`.

## 1. What a program is

A Python module that defines

```python
class Policy:
    def __init__(self, rules):   # rules: the parts of the observation that never change (section 3, "rules")
        ...
    def decide(self, obs):       # obs: the dictionary of section 3
        return ("get", 3)        # one command of section 4, or None to stop for good
```

- It may import only: math, collections, heapq, itertools, functools, typing, dataclasses, numpy. No files, network,
  model clients, clock or randomness. A file that breaks this is refused before it plays.
- `decide` may keep memory in `self`. A new `Policy` is made for every episode.
- If `decide` raises, or returns a command that is illegal, one tick is lost, the fact is recorded, and the episode
  goes on. A program must never crash: every branch returns a command or None.
- Returning None ends the program's part in the episode; what is banked is kept.

## 2. The episode

- A room with a fire that starts in one cell and spreads. The floor is a grid of 16 columns (i, 0 to 15) by 15 rows
  (j, 0 to 14); a cell is 0.2 m. One partition runs across row 5 with a doorway; rows 11 and above are the safe strip.
- Items lie on the floor. Score = value banked / value on the floor at the start. Only banked items count.
- To bank: pick items into the bag, walk to the safe strip, drop. A drop banks the whole bag at once.
- An item on a burning cell loses 2 % of its starting value per tick until picked. A picked item keeps its value.
- The robot has health 100 and loses 2 per tick while its cell burns. At health 0 the episode ends and the bag is lost.
- The episode also ends when half the floor burns, or after 500 ticks. Whatever is in the bag then is lost.
- Time is in ticks (0.1 s). Walking costs 4 ticks per cell, a pick 10 ticks, a drop 5 ticks.

## 3. The observation (`Session.observe()`), plain numbers, strings and lists

| key | meaning |
|---|---|
| `tick`, `ticks_left` | time now, and ticks until the 500-tick cap |
| `health`, `max_health` | the robot's health |
| `burning_share`, `end_share` | share of the floor burning now; the share that ends the episode (0.5) |
| `robot` | `{"cell": [i, j], "x", "y", "in_safe": bool, "in_fire": bool}` |
| `bag`, `bag_value` | ids of the items carried, and what they are worth together |
| `banked_value`, `total_value`, `score` | banked so far; value at the start; banked / total |
| `items` | one record per item, in id order (below) |
| `home` | `{"cells_away", "ticks"}`: a fire-free route to the safe strip and the ticks to walk it and bank; both None if there is none |
| `grid` | `{"nx": 16, "ny": 15, "cell_m": 0.2, "burning": [[i, j], ...], "walls": [[i, j], ...], "safe_rows_from": 11, "open": [[i, j], ...]}`; `open` lists the cells the robot can stand on |
| `job` | None, or the pick or drop under way |
| `last_command`, `last_result` | the previous command as a list, and `{"ticks", "done", "reason"}`; both None at the start |
| `costs` | `{"ticks_per_cell": 4, "pick_ticks": 10, "drop_ticks": 5, "item_loss_per_tick": 0.02, "health_loss_per_tick": 2.0}` |

An item record: `{"id", "cell": [i, j], "value" (now), "start" (at the beginning), "where": "floor" | "bag" | "saved" | "lost",
"burning": bool, "cells_away", "ticks_to_get"}`. `cells_away` and `ticks_to_get` describe a fire-free route to a cell from
which the item can be picked (its own cell or one of the 8 around it); both are None when there is no such route or
the item is not on the floor.

`rules` (given to `__init__`) holds `api_version`, `costs`, `end_share`, `max_health`, `total_value`.

The whole room is visible: every item and every burning cell. What is NOT visible: where the fire will be later.

## 4. Commands

| command | what the robot does | result when it cannot |
|---|---|---|
| `("get", k)` | walks by a fire-free route into reach of item k and picks it | "no route" (0 ticks if there is none from the start) |
| `("get", k, True)` | the same, but the route may cross fire (costs health) | "episode over" if it dies on the way |
| `("home",)` | walks by a fire-free route to the safe strip and banks the bag | "no route"; "refused" with an empty bag |
| `("home", True)` | the same, through fire if it must | |
| `("go", (i, j))` / `("go", (i, j), True)` | walks to a cell of `grid["open"]` | "no route" |
| `("pick", k)` / `("pick",)` | picks item k, or any item in reach, without walking | "refused" |
| `("drop",)` | banks the bag here | "refused" outside the safe strip or with an empty bag |
| `("wait", n)` | stands n ticks, 1 to 100 | |

A walk re-plans after every cell, so it adapts to the fire. A command returns only when it is finished or has failed;
`decide` is called again after it. A legal command that cannot be done costs what it used (often nothing).

## 5. What the reflex example does, and where it loses

It fetches the most valuable item left, banks after every pick, never walks through fire, and stops when it cannot
get home. It scores about 0.60 to 0.63 on average. It loses value by walking home after every single pick, by
never crossing fire even when the health cost would be small, and by ignoring how soon an item or a route will burn.

## 6. Version 2: the alarm and glass tasks (TASKS.md)

The same room, fire, items and score, plus one of two things. `obs["task"]` is "fire", "alarm" or "glass", and
`rules["api_version"]` is "2". A version 1 program still runs; it just ignores the new keys.

**Alarm.** At a tick drawn uniformly from [`earliest`, `latest`] (you are told the range, not the tick), the doorway
in the partition (row 5) shuts for good, so the far half of the room (rows 0 to 4) can no longer reach the safe
strip. `warning` ticks before that the alarm goes off, and from then on the deadline is known. `obs["alarm"]` =
`{"on", "since", "deadline", "ticks_to_deadline", "passed", "door_open", "door_cells", "earliest", "latest",
"warning", "effect", "signal"}`. `since`, `deadline` and `ticks_to_deadline` are None until the alarm is on. With
`effect` "end", the episode ends at the deadline instead, and the bag is lost.

**Glass.** Some cells have broken glass, always including the two cells of the doorway. Each step onto one costs
`damage` health (standing still on it does not). `obs["glass"]` = `{"cells", "damage", "sweep_ticks", "reach",
"steps_on", "swept", "home_over_glass"}`. Each item record also has `over_glass` = `{"cells_away", "pieces"}`, the
route that may step on glass (None if none). Walking commands keep off glass unless their last word is "glass":

| command | what the robot does |
|---|---|
| `("get", k, "glass")`, `("home", "glass")`, `("go", (i, j), "glass")` | as before, but may step on glass (as few pieces as it can, then the shortest) |
| `("get", k, True, "glass")` | may cross fire and glass |
| `("clear", (i, j))` | walks (off glass) into reach of the glass on cell (i, j) and sweeps it (`sweep_ticks`) |
| `("sweep", (i, j))` / `("sweep",)` | sweeps glass in reach without walking |

## 7. Version 3: the wind, flood, people and extinguisher tasks (fastenough/research/fire/TASKS.md)

`obs["api_version"]` is "3" and `obs["task"]` may also be "wind", "flood", "people" or "extinguisher". Programs for
versions 1 and 2 run unchanged. Each new key below is None outside its own task.

**Wind.** The fire spreads `strength` times faster downwind and `strength` times slower upwind. At a tick drawn from
[`earliest`, `latest`] (you are told the range, not the tick) the wind turns to one of the other three directions.
`obs["wind"]` = `{"direction", "vector", "strength", "turned", "turned_at", "turns", "earliest", "latest", "sideways", "ember", "jump"}`. Each tick each burning cell throws an ember `jump` cells downwind with chance `ember`, lighting the cell where it lands, even beyond a wall.
`direction` is the way the fire is pushed: "east" is +i (columns), "north" is +j (rows, towards the safe strip);
`vector` is the same as [di, dj]. `turned_at` is None until the turn.

**Flood.** Water spreads from a leak, a little like the fire (`spread` per wet neighbour per tick), but never into
walls or burning cells, and wet floor never catches fire. The robot moves `slow` times slower while it stands in
water; an item in water loses `item_loss_per_tick` of its starting value per tick. `obs["flood"]` = `{"wet", "leak",
"slow", "item_loss_per_tick", "spread", "robot_wading"}`; each item also has `in_water`. Routes take the quickest way
(they wade as little as they can), and `ticks_to_get` and `home["ticks"]` count the wading.

**People.** One person (or more) lies beyond the partition. A person is an item with `"kind": "person"` (ids after
the items, listed in `obs["people"]["ids"]`) worth `value`. `("get", k)` helps them up in `help_up_ticks`, only with an
empty bag; then the robot walks `slow` times slower and picks nothing else until it banks with `("home",)`. A person
in fire loses `loss_per_tick_in_fire` of their value per tick. `obs["people"]` = `{"ids", "value",
"loss_per_tick_in_fire", "help_up_ticks", "slow", "with_robot"}`; every item has `kind`.

**Extinguisher.** It lies on one cell, near the robot's start in the main setting. `obs["extinguisher"]` = `{"cell", "held", "charges", "reach", "radius",
"take_ticks", "spray_ticks", "put_out", "cells_away", "source", "regrows"}` (`cells_away` is the walk to it, 0 once
held, None if no fire-free route). A spray puts out every burning cell within `radius` of the cell aimed at. In the
main setting (`regrows` true) the fire's first cell, `source`, never goes out, and the cells put out are floor again:
they no longer hurt the robot or drain items, but they can catch fire again from a burning neighbour. So a spray buys
time and opens routes; it cannot end the fire. (With `regrows` false, the first setting, `source` is None and cells
put out are burnt out for good; they still count as burnt floor for the end of the episode.)

| command | what the robot does |
|---|---|
| `("take",)` | walks next to the extinguisher and takes it (`take_ticks`); it does not use the bag |
| `("spray", (i, j))` | takes the extinguisher first if needed, walks to within `reach` of cell (i, j), sprays (`spray_ticks`, one charge) |
| `("take", True)`, `("spray", (i, j), True)` | the same, but the walk may cross fire |

## 8. Two composed tasks: combo and burst (fastenough/research/fire/TASKS.md section 11)

No new key. **combo** is the alarm, the glass and the people at once: `obs["task"]` is "alarm+glass+people" and
`obs["alarm"]`, `obs["glass"]` and `obs["people"]` are all set, as in sections 6 and 7. **burst** is the fire task
until a pipe bursts at a tick you are not told (between 100 and 300). Until then `obs["task"]` is "fire",
`obs["flood"]` is None and no item has `in_water`, exactly as in the fire task. From the burst on, `obs["flood"]`
and `in_water` appear as in the flood task (section 7), with the leak where the pipe burst.


# The fast program (it plays the burst task)

```python
import heapq
from collections import deque


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.walk = costs.get("ticks_per_cell", 4) or 4
        self.pick_t = costs.get("pick_ticks", 10) or 10
        self.drop_t = costs.get("drop_ticks", 5) or 5
        self.hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        self.iloss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
        self.fs = 9.0  # ticks for the fire front to advance one cell (rough)
        self.skip_free = set()
        self.skip_fire = set()
        self.hist = []

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _maps(self, obs):
        grid = obs["grid"]
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_cells |= burning
        safe_from = grid.get("safe_rows_from", 11)
        nb4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        def fdist(c):
            return fd.get(c, 99)

        safe = [c for c in open_cells if c[1] >= safe_from]

        dhome = {}
        dq = deque()
        for c in safe:
            if c not in burning:
                dhome[c] = 0
                dq.append(c)
        while dq:
            c = dq.popleft()
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in burning and n not in dhome:
                    dhome[n] = dhome[c] + 1
                    dq.append(n)

        # maximin: best route home's smallest distance to fire
        S = {}
        heap = []
        for c in safe:
            if c not in burning:
                v = fdist(c)
                S[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if S.get(c, -1) > v:
                continue
            for di, dj in nb4:
                n = (c[0] + di, c[1] + dj)
                if n in open_cells and n not in burning:
                    cand = min(v, fdist(n))
                    if cand > S.get(n, -1):
                        S[n] = cand
                        heapq.heappush(heap, (-cand, n))

        def fire_dijkstra(sources):
            dist = {}
            h = []
            for c in sources:
                cost = (1 if c in burning else 0, 0)
                if c not in dist or cost < dist[c]:
                    dist[c] = cost
                    heapq.heappush(h, (cost, c))
            while h:
                cost, c = heapq.heappop(h)
                if dist.get(c) != cost:
                    continue
                for di, dj in nb4:
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        nc = (cost[0] + (1 if n in burning else 0), cost[1] + 1)
                        if n not in dist or nc < dist[n]:
                            dist[n] = nc
                            heapq.heappush(h, (nc, n))
            return dist

        return open_cells, burning, fdist, dhome, S, safe, fire_dijkstra

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        self.hist.append((tick, share))
        end_share = obs.get("end_share", self.end_share) or self.end_share

        last, result = obs.get("last_command"), obs.get("last_result")
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        health = obs.get("health", 100) or 0

        if last is not None and result is not None and not result.get("done", True):
            if last[0] == "home":
                if bag:
                    if len(last) > 1 and last[1] is True:
                        return None
                    return ("home", True)
            elif last[0] == "get" and len(last) > 1:
                if len(last) > 2 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip_free.add(last[1])

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor"
                 and (it.get("value") or 0) > 1e-6
                 and it.get("kind", "item") != "person"]

        if not bag and not floor:
            return None

        # estimated ticks until the episode ends
        ticks_left = obs.get("ticks_left", 500 - tick)
        if ticks_left is None:
            ticks_left = 500 - tick
        t_end = float(ticks_left)
        old = None
        for t, s in self.hist:
            if t >= tick - 50:
                old = (t, s)
                break
        if old is not None and tick - old[0] >= 10 and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate)

        open_cells, burning, fdist, dhome, S, safe, fire_dij = self._maps(obs)
        rc = tuple(obs["robot"]["cell"])
        fs = self.fs
        home = obs.get("home") or {}
        ht = home.get("ticks")

        # ---------------- protect the bag ----------------
        if bag:
            if ht is None:
                return ("home", True)
            if ht + 15 >= t_end:
                return ("home",)
            if health < 40:
                return ("home",)
            if obs["robot"].get("in_fire"):
                return ("home",)
            s_r = S.get(rc, 0)
            if ht + 6 > s_r * fs:
                return ("home",)

        def reach(c):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    n = (c[0] + di, c[1] + dj)
                    if n in open_cells:
                        out.append(n)
            return out

        # ---------------- fire-free candidates ----------------
        best, best_score = None, None
        for it in floor:
            k = it["id"]
            tg = it.get("ticks_to_get")
            if tg is None or k in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = [n for n in reach(c) if n not in burning]
            if not rcs:
                continue
            hd = [dhome[n] for n in rcs if n in dhome]
            if not hd:
                continue
            hf = min(hd) * self.walk + self.drop_t
            s_it = max(S.get(n, 0) for n in rcs)
            value = it.get("value") or 0.0
            start = it.get("start") or value
            if it.get("burning"):
                value -= start * self.iloss * tg
            if value <= 0.05:
                continue
            total_t = tg + hf
            if total_t + 8 > t_end:
                continue
            if bag:
                # carrying: keep going only if the way home stays clear
                margin = 8.0 + 25.0 * bag_value / (bag_value + value)
                if total_t + margin > s_it * fs:
                    continue
                extra = max(1.0, tg + hf - (ht or 0))
                if value < 0.5 and extra > 40:
                    continue
                urg = 1.0 + 1.0 / (1.0 + fdist(c))
                score = value * urg / (extra + 10.0)
            else:
                fd_it = fdist(c)
                urg = 1.0 + 1.5 / (1.0 + fd_it) + 1.0 / (1.0 + s_it)
                score = value * urg / (total_t + 20.0)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best)

        if bag:
            return ("home",)

        # ---------------- empty bag: through fire ----------------
        if health < 50:
            return None
        from_robot = fire_dij([rc])
        to_safe = fire_dij(safe)
        best, best_score = None, None
        for it in floor:
            k = it["id"]
            if k in self.skip_fire:
                continue
            if it.get("ticks_to_get") is not None and k not in self.skip_free:
                continue
            c = tuple(it["cell"])
            rcs = reach(c)
            go = [from_robot[n] for n in rcs if n in from_robot]
            back = [to_safe[n] for n in rcs if n in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + b[0]
            steps = g[1] + b[1]
            cost = fires * self.walk * self.hloss * 1.8 + 12
            if health - cost < 25:
                continue
            t_need = steps * self.walk + self.pick_t + self.drop_t
            if t_need + 25 > t_end:
                continue
            value = it.get("value") or 0.0
            if value < 1.5:
                continue
            score = value / (t_need + 5.0 + cost)
            if best_score is None or score > best_score:
                best, best_score = k, score
        if best is not None:
            return ("get", best, True)
        return None
```

# The setting

Before each command the program proposes, `Router.think(obs, proposed)` is asked. If it returns True, the robot stands still for `rules['think_ticks']` ticks (every tick the fire spreads and items burn), then a slow planner chooses the command from the state it finds; the planner is good (it tries every command in several imagined futures) but each call costs those ticks. If False, the program's command is done at once. `rules` holds the observation's never-changing parts plus `think_ticks` (15 or 50 in the test). `obs` is the observation (section 3 on) and `proposed` the program's command. Keep memory in `self` if useful; a new Router is made each episode.

# Reviews: every decision of the program on training rooms, with the planner's verdict

The expected gain of the planner's choice over the program's, in final score (1.0 = everything banked). Gains near 0 mean thinking would have been wasted there. The detailed states of the largest gains follow the list.

room 100 tick 0: program chose get item 7 (worth 8.0 now; about 54 ticks); thinking would gain +0.430 (planner: get item 1 (worth 2.0 now; about 26 ticks))
room 100 tick 58: program chose get item 5 (worth 8.0 now; about 38 ticks); thinking would gain +0.000 (planner: get item 5 (worth 8.0 now; about 38 ticks))
room 100 tick 96: program chose go to the safe strip and bank the bag (worth 8.0; about 45 ticks); thinking would gain +0.227 (planner: get item 1 (worth 2.0 now; about 10 ticks))
room 100 tick 141: program chose get item 2 (worth 5.0 now; about 54 ticks); thinking would gain +0.267 (planner: get item 1 (worth 2.0 now; about 34 ticks))
room 100 tick 195: program chose go to the safe strip and bank the bag (worth 5.0; about 49 ticks); thinking would gain +0.022 (planner: get item 0 (worth 2.0 now; about 58 ticks))
room 100 tick 244: program chose get item 4 (worth 2.0 now; about 18 ticks); thinking would gain +0.033 (planner: get item 0 (worth 2.0 now; about 46 ticks))
room 100 tick 262: program chose go to the safe strip and bank the bag (worth 2.0; about 13 ticks); thinking would gain +0.067 (planner: get item 0 (worth 2.0 now; about 38 ticks))
room 100 tick 275: program chose get item 6 (worth 2.0 now; about 42 ticks); thinking would gain +0.000 (planner: get item 0 (worth 2.0 now; about 46 ticks))
room 100 tick 317: program chose get item 0 (worth 2.0 now; about 14 ticks); thinking would gain +0.000 (planner: get item 0 (worth 2.0 now; about 14 ticks))
room 100 tick 331: program chose go to the safe strip and bank the bag (worth 4.0; about 21 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 4.0; about 21 ticks))
room 101 tick 0: program chose get item 4 (worth 8.0 now; about 22 ticks); thinking would gain +0.127 (planner: get item 7 (worth 5.0 now; about 50 ticks))
room 101 tick 20: program chose get item 2 (worth 8.0 now; about 30 ticks); thinking would gain +0.195 (planner: get item 7 (worth 5.0 now; about 46 ticks))
room 101 tick 50: program chose get item 6 (worth 2.0 now; about 10 ticks); thinking would gain +0.049 (planner: get item 1 (worth 2.0 now; about 42 ticks))
room 101 tick 60: program chose get item 5 (worth 5.0 now; about 70 ticks); thinking would gain +0.121 (planner: get item 7 (worth 5.0 now; about 66 ticks))
room 101 tick 130: program chose go to the safe strip and bank the bag (worth 23.0; about 13 ticks); thinking would gain +0.000 (planner: get item 0 (worth 1.0 now; about 66 ticks))
room 101 tick 143: program chose get item 1 (worth 2.0 now; about 62 ticks); thinking would gain +0.000 (planner: get item 1 (worth 2.0 now; about 62 ticks))
room 101 tick 147: program chose get item 0 (worth 1.0 now; about 70 ticks); thinking would gain +0.000 (planner: get item 0 (worth 1.0 now; about 70 ticks))
room 101 tick 217: program chose go to the safe strip and bank the bag (worth 1.0; about 17 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 1.0; about 17 ticks))
room 102 tick 0: program chose get item 3 (worth 5.0 now; about 10 ticks); thinking would gain +0.203 (planner: get item 0 (worth 5.0 now; about 30 ticks))
room 102 tick 10: program chose get item 4 (worth 3.0 now; about 26 ticks); thinking would gain +0.330 (planner: get item 1 (worth 5.0 now; about 38 ticks))
room 102 tick 38: program chose go to the safe strip and bank the bag (worth 8.0; about 21 ticks); thinking would gain +0.041 (planner: get item 0 (worth 5.0 now; about 46 ticks))
room 102 tick 59: program chose get item 0 (worth 5.0 now; about 62 ticks); thinking would gain +0.000 (planner: get item 0 (worth 5.0 now; about 62 ticks))
room 102 tick 121: program chose go to the safe strip and bank the bag (worth 5.0; about 37 ticks); thinking would gain +0.075 (planner: get item 2 (worth 2.0 now; about 14 ticks))
room 102 tick 158: program chose get item 7 (worth 1.0 now; about 26 ticks); thinking would gain +0.000 (planner: get item 7 (worth 1.0 now; about 26 ticks))
room 102 tick 184: program chose go to the safe strip and bank the bag (worth 1.0; about 21 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 1.0; about 21 ticks))
room 103 tick 0: program chose get item 0 (worth 8.0 now; about 30 ticks); thinking would gain +0.027 (planner: get item 6 (worth 3.0 now; about 38 ticks))
room 103 tick 28: program chose go to the safe strip and bank the bag (worth 8.0; about 45 ticks); thinking would gain +0.007 (planner: get item 6 (worth 3.0 now; about 18 ticks))
room 103 tick 81: program chose get item 7 (worth 8.0 now; about 78 ticks); thinking would gain +0.000 (planner: get item 2 (worth 8.0 now; about 86 ticks))
room 103 tick 159: program chose go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown); thinking would gain +0.000 (planner: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown))
room 104 tick 0: program chose get item 4 (worth 8.0 now; about 22 ticks); thinking would gain +0.056 (planner: get item 0 (worth 2.0 now; about 46 ticks))
room 104 tick 20: program chose get item 6 (worth 3.0 now; about 14 ticks); thinking would gain +0.034 (planner: get item 5 (worth 2.0 now; about 42 ticks))
room 104 tick 34: program chose get item 1 (worth 5.0 now; about 30 ticks); thinking would gain +0.000 (planner: get item 1 (worth 5.0 now; about 30 ticks))
room 104 tick 64: program chose get item 5 (worth 2.0 now; about 18 ticks); thinking would gain +0.023 (planner: get item 0 (worth 2.0 now; about 58 ticks))
room 104 tick 82: program chose get item 2 (worth 3.0 now; about 46 ticks); thinking would gain +0.000 (planner: get item 7 (worth 5.0 now; about 42 ticks))
room 104 tick 128: program chose go to the safe strip and bank the bag (worth 21.0; about 13 ticks); thinking would gain +0.076 (planner: get item 7 (worth 5.0 now; about 38 ticks))
room 104 tick 141: program chose get item 7 (worth 5.0 now; about 46 ticks); thinking would gain +0.000 (planner: get item 7 (worth 5.0 now; about 46 ticks))
room 104 tick 187: program chose go to the safe strip and bank the bag (worth 5.0; about 25 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 5.0; about 25 ticks))
room 104 tick 212: program chose get item 0, walking through fire (worth 2.0 now; no fire-free route, time unknown); thinking would gain +0.000 (planner: get item 0, walking through fire (worth 2.0 now; no fire-free route, time unknown))
room 104 tick 266: program chose go to the safe strip, walking through fire and bank the bag (worth 2.0; no fire-free route, time unknown); thinking would gain +0.000 (planner: go to the safe strip, walking through fire and bank the bag (worth 2.0; no fire-free route, time unknown))
room 105 tick 0: program chose get item 0 (worth 8.0 now; about 14 ticks); thinking would gain +0.198 (planner: get item 2 (worth 8.0 now; about 26 ticks))
room 105 tick 14: program chose go to the safe strip and bank the bag (worth 8.0; about 17 ticks); thinking would gain +0.203 (planner: get item 1 (worth 8.0 now; about 42 ticks))
room 105 tick 31: program chose get item 2 (worth 8.0 now; about 42 ticks); thinking would gain +0.157 (planner: get item 1 (worth 8.0 now; about 54 ticks))
room 105 tick 73: program chose go to the safe strip and bank the bag (worth 8.0; about 33 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 8.0; about 33 ticks))
room 105 tick 106: program chose get item 1 (worth 8.0 now; about 50 ticks); thinking would gain +0.000 (planner: get item 1 (worth 8.0 now; about 50 ticks))
room 105 tick 122: program chose get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown); thinking would gain +0.000 (planner: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown))
room 105 tick 156: program chose go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown); thinking would gain +0.000 (planner: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown))
room 106 tick 0: program chose get item 4 (worth 8.0 now; about 26 ticks); thinking would gain +0.246 (planner: get item 1 (worth 1.0 now; about 10 ticks))
room 106 tick 28: program chose go to the safe strip and bank the bag (worth 8.0; about 21 ticks); thinking would gain +0.057 (planner: get item 1 (worth 1.0 now; about 22 ticks))
room 106 tick 49: program chose get item 3 (worth 5.0 now; about 86 ticks); thinking would gain +0.000 (planner: get item 3 (worth 5.0 now; about 86 ticks))
room 106 tick 53: program chose get item 2 (worth 1.0 now; about 22 ticks); thinking would gain +0.000 (planner: get item 1 (worth 1.0 now; about 26 ticks))
room 106 tick 75: program chose go to the safe strip and bank the bag (worth 1.0; about 9 ticks); thinking would gain +0.000 (planner: get item 1 (worth 1.0 now; about 14 ticks))
room 106 tick 84: program chose get item 1 (worth 1.0 now; about 18 ticks); thinking would gain +0.000 (planner: get item 1 (worth 1.0 now; about 18 ticks))
room 106 tick 102: program chose go to the safe strip and bank the bag (worth 1.0; about 13 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 1.0; about 13 ticks))
room 107 tick 0: program chose get item 5 (worth 8.0 now; about 46 ticks); thinking would gain +0.000 (planner: get item 5 (worth 8.0 now; about 46 ticks))
room 107 tick 44: program chose get item 3 (worth 1.0 now; about 34 ticks); thinking would gain +0.092 (planner: get item 7 (worth 1.0 now; about 50 ticks))
room 107 tick 78: program chose get item 2 (worth 1.0 now; about 26 ticks); thinking would gain +0.105 (planner: get item 7 (worth 1.0 now; about 42 ticks))
room 107 tick 104: program chose go to the safe strip and bank the bag (worth 10.0; about 21 ticks); thinking would gain +0.143 (planner: get item 7 (worth 1.0 now; about 58 ticks))
room 107 tick 125: program chose get item 4 (worth 5.0 now; about 62 ticks); thinking would gain +0.000 (planner: get item 4 (worth 5.0 now; about 62 ticks))
room 107 tick 187: program chose go to the safe strip and bank the bag (worth 5.0; about 49 ticks); thinking would gain +0.092 (planner: get item 7 (worth 1.0 now; about 22 ticks))
room 107 tick 236: program chose get item 0 (worth 1.0 now; about 34 ticks); thinking would gain +0.000 (planner: get item 0 (worth 1.0 now; about 34 ticks))
room 107 tick 270: program chose go to the safe strip and bank the bag (worth 1.0; about 29 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 1.0; about 29 ticks))
room 108 tick 0: program chose get item 7 (worth 8.0 now; about 18 ticks); thinking would gain +0.000 (planner: get item 6 (worth 8.0 now; about 38 ticks))
room 108 tick 20: program chose get item 3 (worth 5.0 now; about 22 ticks); thinking would gain +0.008 (planner: get item 5 (worth 2.0 now; about 50 ticks))
room 108 tick 42: program chose get item 1 (worth 5.0 now; about 42 ticks); thinking would gain +0.000 (planner: get item 6 (worth 8.0 now; about 58 ticks))
room 108 tick 84: program chose get item 5 (worth 2.0 now; about 30 ticks); thinking would gain +0.083 (planner: get item 6 (worth 8.0 now; about 42 ticks))
room 108 tick 114: program chose get item 0 (worth 2.0 now; about 58 ticks); thinking would gain +0.078 (planner: get item 6 (worth 8.0 now; about 62 ticks))
room 108 tick 172: program chose go to the safe strip and bank the bag (worth 21.5; about 21 ticks); thinking would gain +0.068 (planner: get item 6 (worth 8.0 now; about 54 ticks))
room 108 tick 193: program chose get item 6 (worth 8.0 now; about 70 ticks); thinking would gain +0.000 (planner: get item 6 (worth 8.0 now; about 70 ticks))
room 108 tick 263: program chose go to the safe strip and bank the bag (worth 8.0; about 45 ticks); thinking would gain +0.000 (planner: go to the safe strip and bank the bag (worth 8.0; about 45 ticks))
room 109 tick 0: program chose get item 6 (worth 5.0 now; about 42 ticks); thinking would gain +0.393 (planner: get item 4 (worth 3.0 now; about 22 ticks))
room 109 tick 40: program chose get item 5 (worth 5.0 now; about 18 ticks); thinking would gain +0.002 (planner: get item 1 (worth 2.0 now; about 10 ticks))
room 109 tick 58: program chose get item 1 (worth 2.0 now; about 14 ticks); thinking would gain +0.000 (planner: get item 1 (worth 2.0 now; about 14 ticks))
room 109 tick 72: program chose go to the safe strip and bank the bag (worth 12.0; about 17 ticks); thinking would gain +0.005 (planner: get item 3 (worth 2.0 now; about 50 ticks))
room 109 tick 89: program chose get item 3 (worth 2.0 now; about 46 ticks); thinking would gain +0.000 (planner: get item 3 (worth 2.0 now; about 46 ticks))
room 109 tick 143: program chose go to the safe strip and bank the bag (worth 0.0; about 9 ticks); thinking would gain +0.000 (planner: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown))

## Room 100, tick 0 (gain +0.430)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 7 (worth 8.0 now; about 54 ticks)
Planner: get item 1 (worth 2.0 now; about 26 ticks)

## Room 100, tick 141 (gain +0.267)
Time: tick 141; at most 359 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Program: get item 2 (worth 5.0 now; about 54 ticks)
Planner: get item 1 (worth 2.0 now; about 34 ticks)

## Room 100, tick 96 (gain +0.227)
Time: tick 96; at most 404 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 8.0; about 45 ticks)
Planner: get item 1 (worth 2.0 now; about 10 ticks)

## Room 100, tick 262 (gain +0.067)
Time: tick 262; at most 238 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 13.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 1.9 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 47 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 2.0; about 13 ticks)
Planner: get item 0 (worth 2.0 now; about 38 ticks)

## Room 100, tick 244 (gain +0.033)
Time: tick 244; at most 256 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 13.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.3 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 17 ticks; no fire-free route to it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Program: get item 4 (worth 2.0 now; about 18 ticks)
Planner: get item 0 (worth 2.0 now; about 46 ticks)

## Room 101, tick 20 (gain +0.195)
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 2 (worth 8.0 now; about 30 ticks)
Planner: get item 7 (worth 5.0 now; about 46 ticks)

## Room 101, tick 0 (gain +0.127)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 4 (worth 8.0 now; about 22 ticks)
Planner: get item 7 (worth 5.0 now; about 50 ticks)

## Room 101, tick 60 (gain +0.121)
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 5 (worth 5.0 now; about 70 ticks)
Planner: get item 7 (worth 5.0 now; about 66 ticks)

## Room 101, tick 50 (gain +0.049)
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 6 (worth 2.0 now; about 10 ticks)
Planner: get item 1 (worth 2.0 now; about 42 ticks)

## Room 102, tick 10 (gain +0.330)
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 4 (worth 3.0 now; about 26 ticks)
Planner: get item 1 (worth 5.0 now; about 38 ticks)

## Room 102, tick 0 (gain +0.203)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 3 (worth 5.0 now; about 10 ticks)
Planner: get item 0 (worth 5.0 now; about 30 ticks)

## Room 102, tick 121 (gain +0.075)
Time: tick 121; at most 379 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 5.0; about 37 ticks)
Planner: get item 2 (worth 2.0 now; about 14 ticks)

## Room 102, tick 38 (gain +0.041)
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 1): worth 3.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 37 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 8.0; about 21 ticks)
Planner: get item 0 (worth 5.0 now; about 46 ticks)

## Room 103, tick 0 (gain +0.027)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 37.0.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 0 (worth 8.0 now; about 30 ticks)
Planner: get item 6 (worth 3.0 now; about 38 ticks)

## Room 104, tick 128 (gain +0.076)
Time: tick 128; at most 372 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (6, 5): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 21.0; about 13 ticks)
Planner: get item 7 (worth 5.0 now; about 38 ticks)

## Room 104, tick 0 (gain +0.056)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 4 (worth 8.0 now; about 22 ticks)
Planner: get item 0 (worth 2.0 now; about 46 ticks)

## Room 104, tick 20 (gain +0.034)
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 6 (worth 3.0 now; about 14 ticks)
Planner: get item 5 (worth 2.0 now; about 42 ticks)

## Room 104, tick 64 (gain +0.023)
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Program: get item 5 (worth 2.0 now; about 18 ticks)
Planner: get item 0 (worth 2.0 now; about 58 ticks)

## Room 105, tick 14 (gain +0.203)
Time: tick 14; at most 486 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 8.0; about 17 ticks)
Planner: get item 1 (worth 8.0 now; about 42 ticks)

## Room 105, tick 0 (gain +0.198)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 0 (worth 8.0 now; about 14 ticks)
Planner: get item 2 (worth 8.0 now; about 26 ticks)

## Room 105, tick 31 (gain +0.157)
Time: tick 31; at most 469 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 16 cells away, about 74 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Program: get item 2 (worth 8.0 now; about 42 ticks)
Planner: get item 1 (worth 8.0 now; about 54 ticks)

## Room 106, tick 0 (gain +0.246)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (9, 8): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 4 (worth 8.0 now; about 26 ticks)
Planner: get item 1 (worth 1.0 now; about 10 ticks)

## Room 106, tick 28 (gain +0.057)
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 8.0; about 21 ticks)
Planner: get item 1 (worth 1.0 now; about 22 ticks)

## Room 107, tick 104 (gain +0.143)
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 10.0; about 21 ticks)
Planner: get item 7 (worth 1.0 now; about 58 ticks)

## Room 107, tick 78 (gain +0.105)
Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Program: get item 2 (worth 1.0 now; about 26 ticks)
Planner: get item 7 (worth 1.0 now; about 42 ticks)

## Room 107, tick 44 (gain +0.092)
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Program: get item 3 (worth 1.0 now; about 34 ticks)
Planner: get item 7 (worth 1.0 now; about 50 ticks)

## Room 107, tick 187 (gain +0.092)
Time: tick 187; at most 313 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 5.0; about 49 ticks)
Planner: get item 7 (worth 1.0 now; about 22 ticks)

## Room 108, tick 84 (gain +0.083)
Time: tick 84; at most 416 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.4 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 11 ticks; 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Program: get item 5 (worth 2.0 now; about 30 ticks)
Planner: get item 6 (worth 8.0 now; about 42 ticks)

## Room 108, tick 114 (gain +0.078)
Time: tick 114; at most 386 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Program: get item 0 (worth 2.0 now; about 58 ticks)
Planner: get item 6 (worth 8.0 now; about 62 ticks)

## Room 108, tick 172 (gain +0.068)
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 21.5, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (14, 6); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: go to the safe strip and bank the bag (worth 21.5; about 21 ticks)
Planner: get item 6 (worth 8.0 now; about 54 ticks)

## Room 109, tick 0 (gain +0.393)
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Program: get item 6 (worth 5.0 now; about 42 ticks)
Planner: get item 4 (worth 3.0 now; about 22 ticks)

# Task

Write `class Router`: think only where the gain is likely to be worth the ticks spent. Return the whole module in one ```python block.