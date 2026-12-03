# The API a program plays through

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


# A worked example that loads and plays (the reflex)

```python
"""Worked example of a program (fastenough/tasks/fire/programs.py): the official reflex, written against the observation.

It decides exactly as fastenough.tasks.fire.agents.reflex does (tested in fastenough/tasks/fire/tests/test_programs.py), so the reflex's scores apply
to it. A compiled program has this shape: one class Policy with __init__(rules) and decide(obs), nothing imported
beyond the allowed list.

Rules, in order, each decision:
  1. the last "home" failed            -> stop (trapped with the load, or out of time)
  2. something is in the bag           -> ("home",)      bank after every pick
  3. items left that are worth fetching -> ("get", k)    the most valuable; the nearer one on a tie
  4. nothing left                       -> stop
An item whose "get" failed is not tried again: the fire only grows.
"""


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()  # items a "get" could not reach

    def decide(self, obs):
        last, result = obs["last_command"], obs["last_result"]
        if last is not None and not result["done"]:
            if last[0] == "home":
                return None
            if last[0] == "get":
                self.skip.add(last[1])
        if obs["bag"]:
            return ("home",)
        todo = [i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0 and i["id"] not in self.skip]
        if not todo:
            return None
        x, y = obs["robot"]["cell"]
        far = lambda i: abs(i["cell"][0] - x) + abs(i["cell"][1] - y)
        best = max(todo, key=lambda i: (i["value"], -far(i)))
        return ("get", best["id"])
```

# One complete text as the slow agent saw it (for the layout of the room)

You control a robot in a room where a fire is spreading. Items lie on the floor. Carry them to the safe strip and bank them there: only banked items count, each at the value it has when you pick it up.

Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 42.0.
Costs: walking 4 ticks per cell, a pick 10 ticks, banking 5 ticks. An item on a burning cell loses 2 % of its starting value per tick. In fire you lose 2 health per tick.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.

Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank

What you did so far:
  nothing yet

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item, g glass, P a person):
14 ==##############
13 ==#####=========
12 ================
11 ================
10 .......g.....g..
 9 ..g..........g..
 8 ...g...4.....g..
 7 .........R......
 6 .06.............
 5 ######.gg.######
 4 ......1.........
 3 ..............gg
 2 ....5.....g.F...
 1 ....2.3........P
 0 .......g.....7..

Options:
A. get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown)
B. get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown)
C. get item 7, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown)
D. get item 2, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown)
E. get item 0 (worth 2.0 now; about 38 ticks)
F. get item 1, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown)
G. get item 4 (worth 2.0 now; about 14 ticks)
H. get item 6 (worth 2.0 now; about 34 ticks)
I. get item 3, stepping on glass where it must (worth 1.0 now; no fire-free route, time unknown)
J. walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep)
K. walk next to the glass on cell (7, 5) and sweep it (6 ticks to sweep)
L. walk next to the glass on cell (7, 10) and sweep it (6 ticks to sweep)
M. wait 10 ticks

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.524, ended at tick 362 with health 70; 21 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.488; letting the simple rule finish from here: 0.143)
Result: ok, 40 ticks

Decision 2
Time: tick 40; at most 460 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 6.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 41 ticks; no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 14 ticks

Decision 3
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 4.3 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 27 ticks; no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 2 piece(s)
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 2.0 now; about 14 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 14 ticks

Decision 4
Time: tick 68; at most 432 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (5, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 2.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 13 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 1.0 now; about 14 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 14 ticks

Decision 5
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (5, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 9.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 15 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 58 ticks

Decision 6
Time: tick 140; at most 360 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (2, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 26 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 26 ticks

Decision 7
Time: tick 166; at most 334 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 6 at (2, 6): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 22 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 22 ticks

Decision 8
Time: tick 188; at most 312 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 25 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 25 ticks

Decision 9
Time: tick 213; at most 287 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (4, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 224).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 9) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 14 ticks

Decision 10
Time: tick 227; at most 273 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (3, 8) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 11
Time: tick 237; at most 263 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (7, 10) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 18 ticks

Decision 12
Time: tick 255; at most 245 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (6, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (13, 9) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 30 ticks

Decision 13
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 8 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (13, 8) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 6 ticks

Decision 14
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 7 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (13, 10) and sweep it (6 ticks to sweep) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 6 ticks

Decision 15
Time: tick 297; at most 203 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 16
Time: tick 307; at most 193 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 17
Time: tick 317; at most 183 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 18
Time: tick 327; at most 173 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 19
Time: tick 337; at most 163 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 20
Time: tick 347; at most 153 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 45 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 21
Time: tick 357; at most 143 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 49 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: episode over, 5 ticks

## Room 101: final score 0.591, ended at tick 239 with health 85; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  PERSON 8 at (10, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.545)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (7, 5), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  PERSON 8 at (10, 4): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 42 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: ok, 42 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 7), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  PERSON 8 at (10, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 22 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: ok, 22 ticks

Decision 4
Time: tick 88; at most 412 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (4, 7), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 23 ticks left until the deadline (tick 111).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 5 at (15, 10): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (10, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 58 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: ok, 58 ticks

Decision 5
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (14, 9), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 58 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.580)
Result: ok, 58 ticks

Decision 6
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 3.6 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 36 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 18 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.585)
Result: ok, 18 ticks

Decision 7
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 8
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 9
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 10
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 11
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 12
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 13
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 14
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 15
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 16
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 17
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 18
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 19
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 20
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 21
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 22
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 23
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 24
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

Decision 25
Time: tick 222; at most 278 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 8), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 44.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (2, 4): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it that avoids glass
  PERSON 8 at (10, 4): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 1.8 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.591)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 102: final score 0.504, ended at tick 480 with health 70; 40 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (6, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 2 at (10, 2): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 3 at (8, 7): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  PERSON 8 at (11, 3): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.340; letting the simple rule finish from here: 0.340)
Result: ok, 46 ticks

Decision 2
Time: tick 46; at most 454 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (10, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 1): worth 2.9 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 29 ticks; 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 5.0 now; about 18 ticks) (expected final score 0.354; letting the simple rule finish from here: 0.354)
Result: refused, 15 ticks

Decision 3
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4, stepping on glass where it must (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.317; letting the simple rule finish from here: 0.232)
Result: refused, 150 ticks

Decision 4
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.332; letting the simple rule finish from here: 0.332)
Result: refused, 0 ticks

Decision 5
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.369; letting the simple rule finish from here: 0.369)
Result: refused, 0 ticks

Decision 6
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.381; letting the simple rule finish from here: 0.381)
Result: refused, 0 ticks

Decision 7
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.361; letting the simple rule finish from here: 0.361)
Result: refused, 0 ticks

Decision 8
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.342; letting the simple rule finish from here: 0.323)
Result: ok, 10 ticks

Decision 9
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 1.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 15 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.9 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 49 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.347; letting the simple rule finish from here: 0.345)
Result: ok, 10 ticks

Decision 10
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.369; letting the simple rule finish from here: 0.369)
Result: refused, 0 ticks

Decision 11
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.332; letting the simple rule finish from here: 0.332)
Result: refused, 0 ticks

Decision 12
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.360; letting the simple rule finish from here: 0.360)
Result: refused, 0 ticks

Decision 13
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.338; letting the simple rule finish from here: 0.338)
Result: refused, 0 ticks

Decision 14
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.348; letting the simple rule finish from here: 0.348)
Result: refused, 0 ticks

Decision 15
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.360; letting the simple rule finish from here: 0.360)
Result: refused, 0 ticks

Decision 16
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.378; letting the simple rule finish from here: 0.378)
Result: refused, 0 ticks

Decision 17
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.388; letting the simple rule finish from here: 0.388)
Result: refused, 0 ticks

Decision 18
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 2.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 39 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.314; letting the simple rule finish from here: 0.303)
Result: ok, 10 ticks

Decision 19
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 28 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 1.7 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 29 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.311; letting the simple rule finish from here: 0.293)
Result: ok, 10 ticks

Decision 20
Time: tick 251; at most 249 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 18 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 1.1 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 19 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.311; letting the simple rule finish from here: 0.293)
Result: ok, 10 ticks

Decision 21
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.5 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 9 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.378; letting the simple rule finish from here: 0.378)
Result: refused, 0 ticks

Decision 22
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.5 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 9 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.361; letting the simple rule finish from here: 0.361)
Result: refused, 0 ticks

Decision 23
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.5 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 9 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.344; letting the simple rule finish from here: 0.344)
Result: refused, 0 ticks

Decision 24
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.5 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 9 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.293; letting the simple rule finish from here: 0.293)
Result: refused, 0 ticks

Decision 25
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.5 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 9 ticks; no fire-free route to it that avoids glass
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.342; letting the simple rule finish from here: 0.342)
Result: refused, 0 ticks

(15 later decisions not shown)

## Room 103: final score 0.225, ended at tick 107 with health 62; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (5, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6, stepping on glass where it must (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.112; letting the simple rule finish from here: 0.000)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 4 cells away, about 36 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: ok, 14 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 5 cells away, about 40 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 11.0; no fire-free route, time unknown) (expected final score 0.168; letting the simple rule finish from here: 0.168)
Result: ok, 49 ticks

Decision 4
Time: tick 99; at most 401 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (4, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 22 cells, stepping on 1 piece(s)
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 23 cells, stepping on 1 piece(s)
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 22 cells, stepping on 1 piece(s)
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 21 cells, stepping on 1 piece(s)
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 19 cells, stepping on 1 piece(s)
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 21 cells, stepping on 1 piece(s)
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 8 ticks

Decision 5
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 6
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 7
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 8
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 9
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 10
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 11
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 12
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 13
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 14
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 15
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 16
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 17
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 18
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 19
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 20
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 21
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 22
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 23
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 24
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

Decision 25
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 104: final score 0.667, ended at tick 310 with health 62; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 1 at (12, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 4 at (5, 7): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  PERSON 8 at (6, 2): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.756; letting the simple rule finish from here: 0.756)
Result: ok, 52 ticks

Decision 2
Time: tick 52; at most 448 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (7, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 3 at (14, 1): worth 5.0 (started at 5); 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 5 at (13, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 6 at (7, 9): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 7 at (6, 5): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.517; letting the simple rule finish from here: 0.517)
Result: refused, 90 ticks

Decision 3
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.628; letting the simple rule finish from here: 0.628)
Result: refused, 0 ticks

Decision 4
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: refused, 0 ticks

Decision 5
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.683; letting the simple rule finish from here: 0.683)
Result: refused, 0 ticks

Decision 6
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: refused, 0 ticks

Decision 7
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: walk next to the glass on cell (6, 7) and sweep it (6 ticks to sweep) (expected final score 0.647; letting the simple rule finish from here: 0.636)
Result: ok, 6 ticks

Decision 8
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: refused, 0 ticks

Decision 9
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.672; letting the simple rule finish from here: 0.672)
Result: refused, 0 ticks

Decision 10
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.644; letting the simple rule finish from here: 0.644)
Result: refused, 0 ticks

Decision 11
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: refused, 0 ticks

Decision 12
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.677; letting the simple rule finish from here: 0.677)
Result: refused, 0 ticks

Decision 13
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: walk next to the glass on cell (5, 9) and sweep it (6 ticks to sweep) (expected final score 0.661; letting the simple rule finish from here: 0.644)
Result: ok, 6 ticks

Decision 14
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.683; letting the simple rule finish from here: 0.683)
Result: refused, 0 ticks

Decision 15
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.678; letting the simple rule finish from here: 0.678)
Result: refused, 0 ticks

Decision 16
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: refused, 0 ticks

Decision 17
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.622; letting the simple rule finish from here: 0.622)
Result: refused, 0 ticks

Decision 18
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.644; letting the simple rule finish from here: 0.644)
Result: refused, 0 ticks

Decision 19
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.683; letting the simple rule finish from here: 0.683)
Result: refused, 0 ticks

Decision 20
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.680; letting the simple rule finish from here: 0.680)
Result: refused, 0 ticks

Decision 21
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.694; letting the simple rule finish from here: 0.694)
Result: refused, 0 ticks

Decision 22
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.606; letting the simple rule finish from here: 0.606)
Result: refused, 0 ticks

Decision 23
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.622; letting the simple rule finish from here: 0.622)
Result: refused, 0 ticks

Decision 24
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.662; letting the simple rule finish from here: 0.662)
Result: refused, 0 ticks

Decision 25
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (6, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.683; letting the simple rule finish from here: 0.683)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 105: final score 0.000, ended at tick 190 with health 12; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  PERSON 8 at (5, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.174; letting the simple rule finish from here: 0.174)
Result: ok, 50 ticks

Decision 2
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (6, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 1 at (10, 1): worth 8.0 (started at 8); 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 2 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.273; letting the simple rule finish from here: 0.273)
Result: blocked, 81 ticks

Decision 3
Time: tick 131; at most 369 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 4
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 5
Time: tick 133; at most 367 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 6
Time: tick 134; at most 366 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 7
Time: tick 135; at most 365 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 8
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 9
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 10
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 11
Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 12
Time: tick 140; at most 360 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 13
Time: tick 141; at most 359 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 14
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 15
Time: tick 143; at most 357 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 16
Time: tick 144; at most 356 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 17
Time: tick 145; at most 355 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 18
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 19
Time: tick 147; at most 353 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 20
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 21
Time: tick 149; at most 351 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 22
Time: tick 150; at most 350 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 23
Time: tick 151; at most 349 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 24
Time: tick 152; at most 348 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

Decision 25
Time: tick 153; at most 347 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 7), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 55.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: blocked, 1 ticks

(35 later decisions not shown)

## Room 106: final score 0.303, ended at tick 75 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 1 at (9, 8): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 17 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.280)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 17 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 14 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 14 ticks

Decision 3
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 30 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 30 ticks

Decision 4
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 5
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 6
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 7
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 8
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 9
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 10
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 11
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 12
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 13
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 14
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 15
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 16
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 17
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 18
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 19
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 20
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 21
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 22
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 23
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 24
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

Decision 25
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 107: final score 0.516, ended at tick 266 with health 40; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (7, 6) and sweep it (6 ticks to sweep) (expected final score 0.435; letting the simple rule finish from here: 0.419)
Result: ok, 8 ticks

Decision 2
Time: tick 8; at most 492 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 2 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.532; letting the simple rule finish from here: 0.387)
Result: ok, 38 ticks

Decision 3
Time: tick 46; at most 454 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (11, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (9, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 2 cells away, about 28 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 5.0; no fire-free route, time unknown) (expected final score 0.379; letting the simple rule finish from here: 0.306)
Result: ok, 49 ticks

Decision 4
Time: tick 95; at most 405 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (8, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (7, 9) and sweep it (6 ticks to sweep) (expected final score 0.274; letting the simple rule finish from here: 0.258)
Result: ok, 10 ticks

Decision 5
Time: tick 105; at most 395 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (8, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.379; letting the simple rule finish from here: 0.362)
Result: ok, 62 ticks

Decision 6
Time: tick 167; at most 333 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (4, 3), health 55 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 3 at (9, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 5 cells away, about 40 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3, stepping on glass where it must (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.494)
Result: ok, 42 ticks

Decision 7
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (8, 5), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 20 ticks left until the deadline (tick 229).
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 3 cells away, about 32 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 10 ticks) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: ok, 10 ticks

Decision 8
Time: tick 219; at most 281 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (8, 5), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 10 ticks left until the deadline (tick 229).
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 3 cells away, about 32 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 26 ticks) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: ok, 26 ticks

Decision 9
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 10
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 11
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 12
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 13
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 14
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 15
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 16
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 17
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 18
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 19
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 20
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 21
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 22
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 23
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 24
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

Decision 25
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 40 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 5.0 of 31.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The deadline has passed. The doorway is SHUT.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  PERSON 8 at (9, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 108: final score 0.000, ended at tick 126 with health 85; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (12, 7): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 18 ticks) (expected final score 0.489; letting the simple rule finish from here: 0.489)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  PERSON 8 at (14, 3): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks) (expected final score 0.489; letting the simple rule finish from here: 0.489)
Result: ok, 30 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 3): worth 1.8 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 45 ticks; no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  PERSON 8 at (14, 3): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, stepping on glass where it must (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.589; letting the simple rule finish from here: 0.489)
Result: refused, 52 ticks

Decision 4
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 5
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 6
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 7
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 8
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 9
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 10
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 11
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 12
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 13
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 14
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 15
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 16
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 17
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 18
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 19
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 20
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 21
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 22
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 23
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 24
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

Decision 25
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 45.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The ALARM IS ON: 11 ticks left until the deadline (tick 113).
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 109: final score 0.350, ended at tick 105 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 1 at (1, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 3 at (10, 9): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 2.0 now; about 14 ticks) (expected final score 0.350; letting the simple rule finish from here: 0.316)
Result: ok, 14 ticks

Decision 2
Time: tick 14; at most 486 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 1 at (1, 7): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 5 at (0, 10): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 46 ticks) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: ok, 46 ticks

Decision 3
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 4
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 5
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 6
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 7
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 8
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 9
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 10
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 11
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 12
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 13
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 14
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 15
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 16
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 17
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 18
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 19
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 20
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 21
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 22
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 23
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 24
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

Decision 25
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 40.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 30 ticks before that.
  The alarm has not gone off yet.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.350; letting the simple rule finish from here: 0.350)
Result: no route, 0 ticks

(35 later decisions not shown)

# The previous round's program

```python
import math


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.fail = {}
        self.fail_count = {}
        self.hist = []
        self.swept_try = set()
        self.waits = 0

    # ---------------------------------------------------------------- helpers
    def _key(self, cmd):
        out = []
        for x in cmd:
            if isinstance(x, (list, tuple)):
                out.append(tuple(x))
            else:
                out.append(x)
        return tuple(out)

    def _blocked(self, cmd, t, span=20, ban=True):
        k = self._key(cmd)
        if ban and self.fail_count.get(k, 0) >= 3:
            return True
        if k in self.fail and t - self.fail[k] < span:
            return True
        return False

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

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        t = obs.get("tick", 0) or 0
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done", True):
            k = self._key(last)
            self.fail[k] = t
            self.fail_count[k] = self.fail_count.get(k, 0) + 1

        costs = obs.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4) or 4
        pick_t = costs.get("pick_ticks", 10) or 10
        drop_t = costs.get("drop_ticks", 5) or 5
        item_loss = costs.get("item_loss_per_tick", 0.02) or 0.02

        robot = obs.get("robot") or {}
        r = robot.get("cell") or [0, 0]
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value", 1.0) or 1.0
        ticks_left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5
        grid = obs.get("grid") or {}
        safe_from = grid.get("safe_rows_from", 11) or 11

        alarm = obs.get("alarm") or {}
        glass = obs.get("glass") or {}
        people = obs.get("people") or {}

        glass_cells = set()
        for c in (glass.get("cells") or []):
            try:
                glass_cells.add((c[0], c[1]))
            except Exception:
                pass
        gdmg = glass.get("damage", 15) or 15

        door = alarm.get("door_cells") or []
        door = [list(d) for d in door if d is not None]
        if not door:
            door = [[c[0], c[1]] for c in glass_cells if c[1] == 5]
        if not door:
            door = [[7, 5], [8, 5]]
        pr = door[0][1]

        door_open = alarm.get("door_open", True) if alarm else True
        if door_open is None:
            door_open = True
        effect = alarm.get("effect", "shut") if alarm else "shut"
        alarm_on = bool(alarm.get("on")) if alarm else False
        earliest = alarm.get("earliest", 100) if alarm else 100
        latest = alarm.get("latest", 300) if alarm else 300
        warning = alarm.get("warning", 30) if alarm else 30
        if earliest is None:
            earliest = 100
        if latest is None:
            latest = 300
        if warning is None:
            warning = 30
        deadline = alarm.get("deadline") if alarm else None

        person_ids = set(people.get("ids") or [])
        slow_p = people.get("slow", 2) or 2
        help_t = people.get("help_up_ticks", 20) or 20
        p_loss = people.get("loss_per_tick_in_fire", 0.05) or 0.05
        with_person = bool(people.get("with_robot")) or any(b in person_ids for b in bag)
        cur_slow = slow_p if with_person else 1

        def far(c):
            return c[1] < pr

        rf = far(r)

        def to_door(c):
            return min(abs(c[0] - d[0]) + abs(c[1] - d[1]) for d in door) + 1

        def home_est(c, slow):
            if far(c):
                cells = to_door(c) + (safe_from - pr)
            else:
                cells = max(0, safe_from - c[1])
            return cells * tpc * slow * 1.2 + drop_t

        # burn rate and horizon
        self.hist.append((t, share))
        self.hist = [h for h in self.hist if t - h[0] <= 80]
        rate = 0.0
        for (t0, s0) in self.hist:
            if t - t0 >= 15:
                rate = max(rate, (share - s0) / float(t - t0))
                break
        rate = max(rate, 0.0012) * 1.2
        horizon = min(ticks_left, (end_share - share) / rate)
        if effect == "end" and alarm_on and deadline is not None:
            horizon = min(horizon, deadline - t)

        def risk(T):
            if not alarm:
                return 0.0
            if alarm.get("passed") or not door_open:
                return 1.0
            if alarm_on and deadline is not None:
                return 0.0 if T + 3 <= deadline else 1.0
            lo = max(earliest, t + warning)
            hi = latest
            if T <= lo:
                return 0.0
            if hi <= lo:
                return 1.0
            return min(1.0, (T - lo) / float(hi - lo))

        h = obs.get("home") or {}
        home_plain = h.get("ticks")
        hog = glass.get("home_over_glass")
        hog_pieces = None
        if hog is not None:
            if isinstance(hog, dict):
                hog_pieces = hog.get("pieces", 1) or 0
            else:
                hog_pieces = 1
        if home_plain is not None:
            home_now = home_plain
        else:
            home_now = home_est(r, cur_slow)

        def home_cmd():
            opts = []
            if home_plain is not None:
                opts.append(("home",))
            if hog_pieces is not None and health - gdmg * hog_pieces > 8:
                opts.append(("home", "glass"))
            opts.append(("home", True))
            opts.append(("home", True, "glass"))
            for o in opts:
                if not self._blocked(o, t, span=10, ban=False):
                    return o
            if robot.get("in_fire"):
                return opts[-1]
            return ("wait", 5)

        def escape_cmd():
            d = min(door, key=lambda d: abs(d[0] - r[0]) + abs(d[1] - r[1]))
            target = (d[0], pr + 1)
            for o in [("go", target), ("go", target, "glass"), ("go", target, True)]:
                if not self._blocked(o, t, span=10):
                    return o
            return None

        # 1. a person with the robot: straight home
        if with_person:
            return home_cmd()

        # 2. protect the bag
        if bag:
            if alarm_on and rf and (effect == "shut" or effect == "end"):
                return home_cmd()
            if horizon - home_now * 1.3 - 10 <= 0:
                return home_cmd()
            if home_plain is None and hog_pieces is None:
                return home_cmd()
            if home_plain is None and not rf and bag_value >= 2:
                return home_cmd()
            if hog_pieces is not None and home_plain is None and health - gdmg * hog_pieces < 25:
                return home_cmd()
            if health <= 30:
                return home_cmd()

        items = obs.get("items") or []
        floor = [i for i in items if i.get("where") == "floor" and (i.get("value") or 0) > 0.01]

        # 3. sweep one doorway glass cell when there is value behind the wall
        door_glass = [d for d in door if (d[0], d[1]) in glass_cells]
        far_value = sum((i.get("value") or 0) for i in floor if far(i.get("cell") or [0, 9]))
        if (door_open and not alarm_on and not rf and door_glass and len(door_glass) == len(door)
                and far_value >= 6 and horizon > 80):
            d = min(door_glass, key=lambda d: abs(d[0] - r[0]) + abs(d[1] - r[1]))
            if abs(d[0] - r[0]) + abs(d[1] - r[1]) <= 6:
                cmd = ("clear", (d[0], d[1]))
                k = self._key(cmd)
                if k not in self.swept_try:
                    self.swept_try.add(k)
                    return cmd
        door_swept = len(door_glass) < len(door)

        # 4. candidates
        best = None
        any_blocked = False
        person_pending = False
        for it in floor:
            iid = it.get("id")
            c = it.get("cell") or [0, 0]
            is_p = it.get("kind") == "person" or iid in person_ids
            v = it.get("value") or 0.0
            start = it.get("start") or v
            pk = help_t if is_p else pick_t
            modes = []
            if it.get("ticks_to_get") is not None:
                modes.append((("get", iid), it.get("ticks_to_get"), 0, False))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                modes.append((("get", iid, "glass"), og.get("cells_away") * tpc + pk + 2,
                               og.get("pieces", 1) or 0, False))
            if not modes:
                est = (abs(c[0] - r[0]) + abs(c[1] - r[1])) * tpc * 1.4 + pk
                modes.append((("get", iid, True, "glass"), est, 1, True))
            chosen = None
            for m in modes:
                if self._blocked(m[0], t):
                    any_blocked = True
                    continue
                chosen = m
                break
            if chosen is None:
                continue
            cmd, ticks, pieces, fire = chosen
            if fire and (health < 60 or v < 3):
                continue
            if is_p:
                if v >= 4:
                    person_pending = True
                if bag:
                    continue
            # health
            hp = health - gdmg * pieces - (25 if fire else 0)
            if (far(c) or rf) and not door_swept and (far(c) != rf or far(c)):
                hp -= gdmg
            if hp < 20:
                continue
            # value at pick
            if it.get("burning"):
                lr = (p_loss if is_p else item_loss) * start
                vp = v - lr * ticks
            else:
                vp = v
            if vp <= 0.05:
                continue
            slow_after = slow_p if is_p else 1
            hf = home_est(c, slow_after)
            if (ticks + hf) * 1.1 + 10 > horizon:
                continue
            # alarm risk
            P = 0.0
            if effect == "end":
                P = risk(t + ticks + hf)
            elif far(c) or rf:
                if not door_open:
                    continue
                if far(c):
                    Tc = t + ticks + to_door(c) * tpc * slow_after * 1.2 + 4
                else:
                    Tc = t + to_door(r) * tpc * 1.2 + 4
                P = risk(Tc)
            if P > 0.35:
                continue
            gain = vp * (1 - P) - P * bag_value
            if gain <= 0:
                continue
            if bag and not is_p:
                extra = max(ticks * 0.6, ticks + hf - home_now)
            else:
                extra = ticks + hf
            score = gain / max(extra, 8.0)
            if far(c) and effect == "shut" and not alarm_on and door_open:
                score *= 1.4
            if is_p and P <= 0.25:
                score *= 3.0
            if best is None or score > best[0]:
                best = (score, cmd, extra)

        if bag:
            if best is None:
                return home_cmd()
            if bag_value >= 0.35 * total and best[2] > 40:
                return home_cmd()
            if person_pending and best[2] > 25:
                return home_cmd()
            return best[1]

        if best is not None:
            self.waits = 0
            return best[1]

        if rf and (alarm_on or not door_open):
            e = escape_cmd()
            if e is not None:
                return e
        if any_blocked and self.waits < 8 and ticks_left > 20:
            self.waits += 1
            return ("wait", 5)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/combo_w3/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.4651,
   "score": 0.6279,
   "ticks": 282,
   "health": 70.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 5e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 8 glass",
    "home glass",
    "get 7",
    "get 3",
    "get 0",
    "home"
   ]
  },
  "111": {
   "reflex": 0.4062,
   "score": 0.625,
   "ticks": 168,
   "health": 85.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 6e-05,
   "slowest_decision": 0.00012,
   "commands": [
    "get 8 glass",
    "home",
    "get 2",
    "get 7",
    "get 0 [no route]",
    "home"
   ]
  },
  "112": {
   "reflex": 0.375,
   "score": 0.675,
   "ticks": 246,
   "health": 70.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 5e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 8 glass",
    "home glass",
    "get 3",
    "get 6",
    "get 2",
    "get 1",
    "get 5",
    "home"
   ]
  },
  "113": {
   "reflex": 0.3061,
   "score": 0.3061,
   "ticks": 106,
   "health": 100.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 6e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 6",
    "home",
    "get 3",
    "get 5",
    "home"
   ]
  },
  "114": {
   "reflex": 0.3077,
   "score": 0.3333,
   "ticks": 196,
   "health": 0.0,
   "died": true,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 3,
   "seconds_per_decision": 5e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 6",
    "get 4",
    "get 5",
    "home",
    "get 1",
    "home",
    "get 7 glass [no route]",
    "get 7 True glass",
    "home True [no route]",
    "home True glass [episode over]"
   ]
  },
  "115": {
   "reflex": 0.2326,
   "score": 0.4419,
   "ticks": 170,
   "health": 70.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 7e-05,
   "slowest_decision": 0.0001,
   "commands": [
    "get 0",
    "home",
    "get 4 glass",
    "get 3",
    "home glass"
   ]
  },
  "116": {
   "reflex": 0.4517,
   "score": 0.6875,
   "ticks": 190,
   "health": 70.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 5e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 8 glass",
    "home glass",
    "get 4",
    "get 1",
    "get 3",
    "home"
   ]
  },
  "117": {
   "reflex": 0.4722,
   "score": 0.4722,
   "ticks": 151,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 6e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 6",
    "home",
    "get 1",
    "home",
    "get 4",
    "get 5",
    "home"
   ]
  },
  "118": {
   "reflex": 0.2059,
   "score": 0.4412,
   "ticks": 153,
   "health": 49.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 5e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 6 glass",
    "get 0 glass",
    "get 5",
    "get 1",
    "get 4",
    "home"
   ]
  },
  "119": {
   "reflex": 0.075,
   "score": 0.3,
   "ticks": 163,
   "health": 18.0,
   "died": false,
   "decisions": 4,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 8 glass",
    "home glass [no route]",
    "home True [no route]",
    "home True glass"
   ]
  }
 },
 "n": 10,
 "mean": 0.491,
 "deaths": 1,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 5e-05,
 "slowest_decision": 0.00012,
 "reflex_mean": 0.3298,
 "gap_to_reflex": 0.1613,
 "gap_interval": [
  0.0943,
  0.2227
 ],
 "ahead_level_behind": [
  8,
  2,
  0
 ]
}

# The task

The program will play the combo task (sections 6 to 8 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.