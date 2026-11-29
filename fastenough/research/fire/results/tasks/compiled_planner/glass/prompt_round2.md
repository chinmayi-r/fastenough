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
Bag: empty. Banked so far: 0.0 of 30.0.
Costs: walking 4 ticks per cell, a pick 10 ticks, banking 5 ticks. An item on a burning cell loses 2 % of its starting value per tick. In fire you lose 2 health per tick.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.

Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank

What you did so far:
  nothing yet

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item, g glass):
14 ==##############
13 ==#####=========
12 ================
11 ================
10 .............g..
 9 ..gg.........g..
 8 .......4........
 7 .........R....g.
 6 .06.............
 5 ######.gg.######
 4 ......1.........
 3 ...............g
 2 ....5.....g.F...
 1 ....2.3.........
 0 .......gg....7g.

Options:
A. get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown)
B. get item 7, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown)
C. get item 2, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown)
D. get item 0 (worth 2.0 now; about 38 ticks)
E. get item 1, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown)
F. get item 4 (worth 2.0 now; about 14 ticks)
G. get item 6 (worth 2.0 now; about 34 ticks)
H. get item 3, stepping on glass where it must (worth 1.0 now; no fire-free route, time unknown)
I. walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep)
J. walk next to the glass on cell (7, 5) and sweep it (6 ticks to sweep)
K. walk next to the glass on cell (14, 7) and sweep it (6 ticks to sweep)
L. wait 10 ticks

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.733, ended at tick 362 with health 58; 19 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.733; letting the simple rule finish from here: 0.683)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 5), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 26 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 26 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 5.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 31 ticks; no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (5, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 2.7 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 17 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 5
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 1.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 7 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 58 ticks

Decision 6
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (2, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 26 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 26 ticks

Decision 7
Time: tick 158; at most 342 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 6 at (2, 6): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 22 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 22 ticks

Decision 8
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 25 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 25 ticks

Decision 9
Time: tick 205; at most 295 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (4, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (3, 9) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 10
Time: tick 215; at most 285 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (4, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 9) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 11
Time: tick 225; at most 275 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (7, 5) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 38 ticks

Decision 12
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 6 ticks

Decision 13
Time: tick 269; at most 231 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 6), health 62 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 8 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: walk next to the glass on cell (14, 7) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 46 ticks

Decision 14
Time: tick 315; at most 185 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 8), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 7 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (13, 9) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 6 ticks

Decision 15
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (13, 8), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (13, 10) and sweep it (6 ticks to sweep) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 16
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (13, 9), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 5 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 17
Time: tick 341; at most 159 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (13, 9), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 5 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 18
Time: tick 351; at most 149 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (13, 9), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 5 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 19
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 50 % burns now.
You: cell (13, 9), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Glass: 5 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: episode over, 1 ticks

## Room 101: final score 0.969, ended at tick 261 with health 70; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 7, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.906; letting the simple rule finish from here: 0.750)
Result: ok, 48 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (3, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 1 at (6, 4): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 5 at (15, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 17 cells, stepping on 1 piece(s)
  item 6 at (2, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 2.0 now; about 18 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.906)
Result: ok, 18 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 2 at (0, 8): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 3 at (13, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 5 at (15, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 6 at (2, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 58 ticks

Decision 4
Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (1, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 22 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.893)
Result: ok, 22 ticks

Decision 5
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (4, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 14 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 14 ticks

Decision 6
Time: tick 160; at most 340 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (3, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 18 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 18 ticks

Decision 7
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (1, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 70 ticks

Decision 8
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 9
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 10
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 11
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 12
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 13
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 14
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 15
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 16
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 17
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 18
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 19
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 20
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 21
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 22
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 23
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 24
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

Decision 25
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 102: final score 0.828, ended at tick 480 with health 70; 30 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (6, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 2 at (10, 2): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 3 at (8, 7): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 0, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.591; letting the simple rule finish from here: 0.388)
Result: ok, 28 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 4.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 47 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 2 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5 (worth 5.0 now; about 26 ticks) (expected final score 0.655; letting the simple rule finish from here: 0.552)
Result: ok, 26 ticks

Decision 3
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (4, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 2.1 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 21 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 6 at (12, 4): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 6 (worth 3.0 now; about 46 ticks) (expected final score 0.784; letting the simple rule finish from here: 0.655)
Result: ok, 46 ticks

Decision 4
Time: tick 100; at most 400 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 2.0 now; about 10 ticks) (expected final score 0.788; letting the simple rule finish from here: 0.788)
Result: ok, 10 ticks

Decision 5
Time: tick 110; at most 390 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (11, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 2 piece(s)
  item 3 at (8, 7): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 42 ticks

Decision 6
Time: tick 152; at most 348 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (8, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 4 at (14, 7): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 10 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 7
Time: tick 162; at most 338 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (8, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 4 at (14, 7): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 34 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 34 ticks

Decision 8
Time: tick 196; at most 304 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (13, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 21 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 21 ticks

Decision 9
Time: tick 217; at most 283 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (9, 8) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 26 ticks

Decision 10
Time: tick 243; at most 257 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (10, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 26 ticks

Decision 11
Time: tick 269; at most 231 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (8, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: walk next to the glass on cell (7, 5) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 6 ticks

Decision 12
Time: tick 275; at most 225 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (8, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: walk next to the glass on cell (3, 8) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 26 ticks

Decision 13
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (4, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 8 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 9) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 14 ticks

Decision 14
Time: tick 315; at most 185 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (3, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 7 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 10) and sweep it (6 ticks to sweep) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 15
Time: tick 325; at most 175 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 16
Time: tick 335; at most 165 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 17
Time: tick 345; at most 155 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 18
Time: tick 355; at most 145 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 19
Time: tick 365; at most 135 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 20
Time: tick 375; at most 125 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 21
Time: tick 385; at most 115 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 22
Time: tick 395; at most 105 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 23
Time: tick 405; at most 95 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 24
Time: tick 415; at most 85 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 25
Time: tick 425; at most 75 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Glass: 6 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

(5 later decisions not shown)

## Room 103: final score 0.297, ended at tick 107 with health 70; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (5, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6, stepping on glass where it must (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.149; letting the simple rule finish from here: 0.122)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 14 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 11.0; no fire-free route, time unknown) (expected final score 0.223; letting the simple rule finish from here: 0.223)
Result: ok, 49 ticks

Decision 4
Time: tick 99; at most 401 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (4, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 23 cells, stepping on 1 piece(s)
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 23 cells, stepping on 1 piece(s)
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 22 cells, stepping on 1 piece(s)
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 21 cells, stepping on 1 piece(s)
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 19 cells, stepping on 1 piece(s)
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 21 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 8 ticks

Decision 5
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 6
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 7
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 8
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 9
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 10
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 11
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 12
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 13
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 14
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 15
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 16
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 17
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 18
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 19
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 20
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 21
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 22
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 23
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 24
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

Decision 25
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 104: final score 0.849, ended at tick 328 with health 70; 20 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 1 at (12, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 4 at (5, 7): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0, stepping on glass where it must (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.808; letting the simple rule finish from here: 0.788)
Result: ok, 58 ticks

Decision 2
Time: tick 58; at most 442 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (4, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (5, 7): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 5 at (13, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 6 at (7, 9): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 7 at (6, 5): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.830)
Result: ok, 46 ticks

Decision 3
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: no route, 0 ticks

Decision 4
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: no route, 0 ticks

Decision 5
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: no route, 0 ticks

Decision 6
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: no route, 0 ticks

Decision 7
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (6, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 8
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (11, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 34 ticks) (expected final score 0.847; letting the simple rule finish from here: 0.811)
Result: ok, 34 ticks

Decision 9
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 4.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 40 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 4.0 now; no fire-free route, time unknown) (expected final score 0.818; letting the simple rule finish from here: 0.818)
Result: no route, 0 ticks

Decision 10
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 4.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 40 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 4.0 now; no fire-free route, time unknown) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: no route, 0 ticks

Decision 11
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 4.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 40 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 4.0 now; no fire-free route, time unknown) (expected final score 0.833; letting the simple rule finish from here: 0.833)
Result: no route, 0 ticks

Decision 12
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 6), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 4.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 40 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 42 ticks) (expected final score 0.842; letting the simple rule finish from here: 0.833)
Result: ok, 42 ticks

Decision 13
Time: tick 214; at most 286 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (12, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (7, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 26 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 26 ticks

Decision 14
Time: tick 240; at most 260 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (8, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 15
Time: tick 274; at most 226 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 28.0; about 9 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 9 ticks

Decision 16
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (3, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 10) and sweep it (6 ticks to sweep) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 6 ticks

Decision 17
Time: tick 289; at most 211 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (3, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (3, 8) and sweep it (6 ticks to sweep) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 14 ticks

Decision 18
Time: tick 303; at most 197 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (4, 8) and sweep it (6 ticks to sweep) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 6 ticks

Decision 19
Time: tick 309; at most 191 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (3, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: walk next to the glass on cell (5, 9) and sweep it (6 ticks to sweep) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 20
Time: tick 319; at most 181 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (4, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Glass: 8 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: episode over, 9 ticks

## Room 105: final score 0.558, ended at tick 143 with health 70; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep) (expected final score 0.477; letting the simple rule finish from here: 0.384)
Result: ok, 12 ticks

Decision 2
Time: tick 12; at most 488 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 2 cells, stepping on 1 piece(s)
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.628; letting the simple rule finish from here: 0.424)
Result: ok, 30 ticks

Decision 3
Time: tick 42; at most 458 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 2), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7 (worth 8.0 now; about 30 ticks) (expected final score 0.605; letting the simple rule finish from here: 0.581)
Result: ok, 30 ticks

Decision 4
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (5, 1), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.279; letting the simple rule finish from here: 0.278)
Result: ok, 54 ticks

Decision 5
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 6
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 7
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 8
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 9
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 10
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 11
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 12
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 13
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 14
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 15
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 16
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 17
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 18
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 19
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 20
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 21
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 22
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 23
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 24
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

Decision 25
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.558; letting the simple rule finish from here: 0.558)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 106: final score 0.476, ended at tick 75 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 1 at (9, 8): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.440)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 14 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 14 ticks

Decision 3
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 2 piece(s)
  item 4 at (14, 6): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 2 piece(s)
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 30 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 30 ticks

Decision 4
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 5
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 6
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 7
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 8
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 9
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 10
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 11
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 12
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 13
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 14
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 15
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 16
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 17
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 18
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 19
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 20
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 21
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 22
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 23
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 24
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

Decision 25
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 107: final score 0.947, ended at tick 402 with health 94; 13 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep) (expected final score 0.750; letting the simple rule finish from here: 0.735)
Result: ok, 12 ticks

Decision 2
Time: tick 12; at most 488 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 38 ticks) (expected final score 0.934; letting the simple rule finish from here: 0.895)
Result: ok, 38 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 10 ticks) (expected final score 0.908; letting the simple rule finish from here: 0.908)
Result: ok, 10 ticks

Decision 4
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 6.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 50 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.908)
Result: ok, 50 ticks

Decision 5
Time: tick 110; at most 390 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: walk next to the glass on cell (0, 2) and sweep it (6 ticks to sweep) (expected final score 0.934; letting the simple rule finish from here: 0.908)
Result: ok, 18 ticks

Decision 6
Time: tick 128; at most 372 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 17 cells away, about 73 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 2) and sweep it (6 ticks to sweep) (expected final score 0.908; letting the simple rule finish from here: 0.895)
Result: ok, 6 ticks

Decision 7
Time: tick 134; at most 366 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 17 cells away, about 73 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.933; letting the simple rule finish from here: 0.933)
Result: ok, 10 ticks

Decision 8
Time: tick 144; at most 356 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 17 cells away, about 73 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 42 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.908)
Result: ok, 42 ticks

Decision 9
Time: tick 186; at most 314 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 41 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 38 ticks) (expected final score 0.961; letting the simple rule finish from here: 0.947)
Result: ok, 38 ticks

Decision 10
Time: tick 224; at most 276 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.947)
Result: ok, 10 ticks

Decision 11
Time: tick 234; at most 266 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (15, 2): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 18.0; about 21 ticks) (expected final score 0.961; letting the simple rule finish from here: 0.961)
Result: ok, 21 ticks

Decision 12
Time: tick 255; at most 245 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 18.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 7 at (15, 2): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 78 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.947)
Result: ok, 78 ticks

Decision 13
Time: tick 333; at most 167 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (14, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 18.0 of 19.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 18 cells away, about 77 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 1.0; about 77 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.947)
Result: episode over, 69 ticks

## Room 108: final score 0.939, ended at tick 500 with health 26; 14 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 7 at (12, 7): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (10, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 1 at (6, 9): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 2 at (0, 3): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 7 at (12, 7): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 2.0 now; about 50 ticks) (expected final score 0.954; letting the simple rule finish from here: 0.939)
Result: ok, 54 ticks

Decision 3
Time: tick 98; at most 402 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (1, 3), health 73 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 1 at (6, 9): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 20 cells, stepping on 1 piece(s)
  item 4 at (12, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 18 cells, stepping on 1 piece(s)
  item 7 at (12, 7): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.909; letting the simple rule finish from here: 0.894)
Result: ok, 74 ticks

Decision 4
Time: tick 172; at most 328 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (11, 7), health 56 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4, stepping on glass where it must (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.924; letting the simple rule finish from here: 0.909)
Result: ok, 58 ticks

Decision 5
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (11, 3), health 41 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 1 at (6, 9): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 46 ticks

Decision 6
Time: tick 276; at most 224 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (7, 8), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 38 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 38 ticks

Decision 7
Time: tick 314; at most 186 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (14, 8), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 27.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 18 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 18 ticks

Decision 8
Time: tick 332; at most 168 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (13, 7), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 29.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 58 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 58 ticks

Decision 9
Time: tick 390; at most 110 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (3, 9), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: 8 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 31.0; about 13 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 13 ticks

Decision 10
Time: tick 403; at most 97 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (3, 11), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (2, 9) and sweep it (6 ticks to sweep) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 10 ticks

Decision 11
Time: tick 413; at most 87 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (3, 10), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 33.0.
Glass: 11 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (0, 10) and sweep it (6 ticks to sweep) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 14 ticks

Decision 12
Time: tick 427; at most 73 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (1, 10), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 33.0.
Glass: 10 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (0, 9) and sweep it (6 ticks to sweep) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 6 ticks

Decision 13
Time: tick 433; at most 67 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (1, 10), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 33.0.
Glass: 9 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: walk next to the glass on cell (4, 7) and sweep it (6 ticks to sweep) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 22 ticks

Decision 14
Time: tick 455; at most 45 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 8), health 26 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 33.0.
Glass: 8 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: walk next to the glass on cell (14, 7) and sweep it (6 ticks to sweep) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: episode over, 45 ticks

## Room 109: final score 0.000, ended at tick 70 with health 85; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 1 at (1, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 3 at (10, 9): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 4, stepping on glass where it must (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.500; letting the simple rule finish from here: 0.452)
Result: ok, 32 ticks

Decision 2
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 4), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 7 at (1, 4): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7 (worth 8.0 now; about 38 ticks) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: ok, 38 ticks

Decision 3
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 4
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 5
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 6
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 7
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 8
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 9
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 10
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 11
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 12
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 13
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 14
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 15
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 16
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 17
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 18
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 19
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 20
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 21
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 22
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 23
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 24
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

Decision 25
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (2, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.000; letting the simple rule finish from here: 0.000)
Result: no route, 0 ticks

(35 later decisions not shown)

# The previous round's program

```python
import math
import heapq
from collections import deque

BIG = 10 ** 6
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))


def _key(x):
    if isinstance(x, (list, tuple)):
        return tuple(_key(y) for y in x)
    return x


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        self.failed = {}
        self.hist = []

    # ------------------------------------------------------------------
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                try:
                    return ("home",) if obs.get("bag") else None
                except Exception:
                    return None

    # ------------------------------------------------------------------
    def _note_failure(self, obs):
        last = obs.get("last_command")
        res = obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.failed[_key(last)] = obs.get("tick", 0)

    def _failed(self, cmd, tick):
        t = self.failed.get(_key(cmd))
        return t is not None and tick - t < 40

    def _home_cmd(self, obs, tick):
        h = obs.get("home") or {}
        opts = []
        if h.get("ticks") is not None:
            opts.append(("home",))
        opts += [("home", "glass"), ("home", True, "glass"), ("home", True)]
        for o in opts:
            if not self._failed(o, tick):
                return o
        return ("wait", 5)

    def _fallback(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0)
        if obs.get("bag"):
            return self._home_cmd(obs, tick)
        best = None
        for it in obs.get("items") or []:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0:
                continue
            if it.get("ticks_to_get") is None:
                continue
            cmd = ("get", it["id"])
            if self._failed(cmd, tick):
                continue
            if best is None or it["value"] > best[0]:
                best = (it["value"], cmd)
        return best[1] if best else None

    # ------------------------------------------------------------------
    def _decide(self, obs):
        self._note_failure(obs)
        tick = obs.get("tick", 0) or 0
        grid = obs["grid"]
        nx = grid.get("nx", 16)
        safe_from = grid.get("safe_rows_from", 11)
        open_set = set(tuple(c) for c in (grid.get("open") or []))
        burning = set(tuple(c) for c in (grid.get("burning") or []))
        g = obs.get("glass") or {}
        glass = set(tuple(c) for c in (g.get("cells") or []))
        dmg = g.get("damage", 15) or 15
        costs = obs.get("costs") or {}
        tw = costs.get("ticks_per_cell", 4) or 4
        pick_t = costs.get("pick_ticks", 10) or 10
        drop_t = costs.get("drop_ticks", 5) or 5
        loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        health = obs.get("health", 100) or 0
        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0) or 0

        walkable = open_set | glass
        nonwall = walkable | burning
        passable = walkable - burning

        # ---- fire distance map
        fd = {}
        dq = deque()
        for c in burning:
            fd[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for d in N4:
                n = (c[0] + d[0], c[1] + d[1])
                if n in nonwall and n not in fd:
                    fd[n] = fd[c] + 1
                    dq.append(n)

        # ---- home maps (reverse Dijkstra), value = (pieces, steps)
        def home_map(allow_glass):
            dist = {}
            heap = []
            for c in passable:
                if c[1] >= safe_from and (allow_glass or c not in glass):
                    dist[c] = (0, 0)
                    heap.append(((0, 0), c))
            heapq.heapify(heap)
            while heap:
                k, c = heapq.heappop(heap)
                if dist.get(c) != k:
                    continue
                for d in N4:
                    n = (c[0] + d[0], c[1] + d[1])
                    if n not in passable:
                        continue
                    if n in glass and not allow_glass:
                        continue
                    nk = (k[0] + (1 if c in glass else 0), k[1] + 1)
                    if n not in dist or nk < dist[n]:
                        dist[n] = nk
                        heapq.heappush(heap, (nk, n))
            return dist

        hm_free = home_map(False)
        hm_glass = home_map(True)

        # ---- partition and doorway
        prow = None
        best_cnt = None
        for j in range(1, max(2, safe_from - 1)):
            cnt = sum(1 for i in range(nx) if (i, j) in nonwall)
            if best_cnt is None or cnt < best_cnt:
                best_cnt, prow = cnt, j
        if best_cnt is None or best_cnt > max(1, nx // 3) or best_cnt == 0:
            prow = None
        D = [c for c in nonwall if prow is not None and c[1] == prow]
        fd_door = min([fd.get(c, BIG) for c in D]) if D else BIG

        def far(c):
            return prow is not None and c[1] < prow

        def door_dist(c):
            if not D:
                return 0
            return min(abs(c[0] - d[0]) + abs(c[1] - d[1]) for d in D)

        # ---- time left estimate
        s = obs.get("burning_share", 0) or 0
        e = obs.get("end_share", 0.5) or 0.5
        ticks_left = obs.get("ticks_left", 500)
        if ticks_left is None:
            ticks_left = 500
        self.hist.append((tick, len(burning), s))
        rate = s / tick if tick > 0 else 0.0
        for (t0, n0, s0) in self.hist:
            if 20 <= tick - t0 <= 80:
                rate = max(rate, (s - s0) / float(tick - t0))
                break
        est = BIG
        if rate > 0:
            est = max(0.0, e - s) / (rate * 1.6)
        if s >= 0.05 and tick > 0:
            est2 = tick * (math.sqrt(e / s) - 1.0)
            est = 0.5 * (est + est2) if est < BIG else est2
        rem = min(float(ticks_left), 0.85 * est if est < BIG else float(BIG))

        # ---- fire front speed
        tpc = 10.0
        n_now = len(burning)
        for (t0, n0, s0) in self.hist:
            if 15 <= tick - t0 <= 80:
                dr = math.sqrt(n_now / 2.0) - math.sqrt(n0 / 2.0)
                if dr > 0.05:
                    tpc = (tick - t0) / dr
                break
        tpc = max(5.0, min(25.0, tpc))
        tpc_eff = 0.7 * tpc

        def door_ok(t_need):
            if fd_door >= BIG:
                return True
            return fd_door * tpc_eff > t_need + 10

        H = 1.0 if health > 60 else 2.0

        # ---- robot's own way home
        h = obs.get("home") or {}
        if h.get("ticks") is not None:
            th_now = h["ticks"]
        elif robot in hm_glass:
            th_now = hm_glass[robot][1] * tw + drop_t
        else:
            th_now = 0

        # ---- evaluate items
        best = None
        for it in obs.get("items") or []:
            if it.get("where") != "floor":
                continue
            if it.get("kind") not in (None, "item"):
                continue
            v = it.get("value", 0) or 0
            if v <= 0.05:
                continue
            k = it["id"]
            c = tuple(it["cell"])
            opts = []
            if it.get("ticks_to_get") is not None:
                opts.append((("get", k), it["ticks_to_get"], 0))
            og = it.get("over_glass")
            if isinstance(og, dict) and og.get("cells_away") is not None:
                p = og.get("pieces", 1) or 0
                opts.append((("get", k, "glass"), og["cells_away"] * tw + pick_t, p))
            opts = [o for o in opts if not self._failed(o[0], tick)]
            if not opts:
                continue
            cmd, t1, p1 = min(opts, key=lambda o: o[1] + o[2] * dmg * H)

            R = [(c[0] + a, c[1] + b) for a, b in N8]
            R = [r for r in R if r in passable]
            ret = []
            f = [hm_free[r][1] for r in R if r in hm_free]
            if f:
                ret.append((min(f) * tw + drop_t, 0))
            gl = [hm_glass[r] for r in R if r in hm_glass]
            if gl:
                pg, sg = min(gl)
                ret.append((sg * tw + drop_t, pg))
            if not ret:
                continue
            t2, p2 = min(ret, key=lambda o: o[0] + o[1] * dmg * H)
            t2 += tw  # slack

            burning_item = bool(it.get("burning"))
            # time
            if t1 + t2 > rem - 10:
                continue
            # health
            need = dmg * (p1 + p2) + (10 if burning_item else 0)
            if health - need < 15:
                continue
            # doorway
            if far(c):
                if not door_ok(t1 + tw * door_dist(c)):
                    continue
            elif far(robot):
                if not door_ok(tw * door_dist(robot)):
                    continue
            # value at pick
            start = it.get("start", v) or v
            v_at = v - (loss * start * t1 if burning_item else 0.0)
            if v_at <= 0.05:
                continue
            r_cells = fd.get(c, BIG)
            if far(c):
                r_cells = min(r_cells, fd_door)
            urg = 1.0 + 1.5 * math.exp(-min(r_cells, 50) / 4.0)
            if far(c):
                urg *= 2.0
            pri = v_at * urg / (t1 + p1 * dmg * H + 12.0)
            if best is None or pri > best["pri"]:
                best = {"pri": pri, "cmd": cmd, "t1": t1, "t2": t2, "v": v_at,
                        "cell": c, "glass": p1 > 0}

        # ---- with a bag: protect it
        if bag:
            if far(robot) and D and not door_ok(tw * door_dist(robot) + 10):
                return self._home_cmd(obs, tick)
            if th_now + 10 >= rem:
                return self._home_cmd(obs, tick)
            if best is None:
                return self._home_cmd(obs, tick)
            if best["t1"] + best["t2"] > 0.6 * rem and bag_value > best["v"]:
                return self._home_cmd(obs, tick)
            if (not far(robot)) and far(best["cell"]) and bag_value >= 2 \
                    and h.get("ticks") is not None and h["ticks"] <= 30:
                return self._home_cmd(obs, tick)

        if best is None:
            return self._home_cmd(obs, tick) if bag else None

        # ---- sweep the doorway glass when crossing over it
        if best["glass"] and D and far(robot) != far(best["cell"]):
            dg = [c for c in D if c in glass and c not in burning]
            dg = [c for c in dg if not self._failed(("clear", c), tick)]
            if dg:
                tgt = min(dg, key=lambda c: abs(c[0] - robot[0]) + abs(c[1] - robot[1]))
                dist = abs(tgt[0] - robot[0]) + abs(tgt[1] - robot[1])
                cheap = dist <= 3 and door_ok(dist * tw + 6 + 40)
                needy = health < 50 and dist <= 8 and door_ok(dist * tw + 6 + 20)
                if cheap or needy:
                    return ("clear", (tgt[0], tgt[1]))

        return best["cmd"]
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/glass/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.6452,
   "ticks": 159,
   "health": 100.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00093,
   "slowest_decision": 0.00102,
   "commands": [
    "get 5",
    "get 3",
    "get 7",
    "get 0",
    "home"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 151,
   "health": 100.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00088,
   "slowest_decision": 0.00101,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "get 0",
    "home"
   ]
  },
  "112": {
   "reflex": 0.5357,
   "score": 1.0,
   "ticks": 312,
   "health": 70.0,
   "died": false,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00093,
   "slowest_decision": 0.00101,
   "commands": [
    "get 3",
    "home",
    "get 4 glass",
    "get 0",
    "get 7",
    "get 6 glass",
    "get 2",
    "get 5",
    "get 1",
    "home"
   ]
  },
  "113": {
   "reflex": 0.4054,
   "score": 0.4054,
   "ticks": 90,
   "health": 100.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00096,
   "slowest_decision": 0.00104,
   "commands": [
    "get 6",
    "get 3",
    "home",
    "get 5",
    "home"
   ]
  },
  "114": {
   "reflex": 0.4444,
   "score": 0.623,
   "ticks": 238,
   "health": 30.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00078,
   "slowest_decision": 0.00102,
   "commands": [
    "get 7 glass",
    "get 3",
    "get 2",
    "home glass",
    "get 1",
    "get 0",
    "home glass [no route]",
    "home True glass"
   ]
  },
  "115": {
   "reflex": 0.3226,
   "score": 0.6774,
   "ticks": 224,
   "health": 55.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00093,
   "slowest_decision": 0.00099,
   "commands": [
    "get 0",
    "get 7",
    "home",
    "get 3 glass",
    "get 4",
    "home glass"
   ]
  },
  "116": {
   "reflex": 0.6022,
   "score": 0.7222,
   "ticks": 188,
   "health": 70.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00094,
   "slowest_decision": 0.00106,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "home",
    "get 6 glass",
    "home glass"
   ]
  },
  "117": {
   "reflex": 0.7083,
   "score": 0.9167,
   "ticks": 200,
   "health": 70.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00096,
   "slowest_decision": 0.00103,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "home",
    "get 7 glass",
    "get 0",
    "get 5 glass",
    "home"
   ]
  },
  "118": {
   "reflex": 0.3182,
   "score": 0.3182,
   "ticks": 87,
   "health": 100.0,
   "died": false,
   "decisions": 5,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00102,
   "slowest_decision": 0.00109,
   "commands": [
    "get 0",
    "get 5",
    "get 1",
    "get 4",
    "home"
   ]
  },
  "119": {
   "reflex": 0.1071,
   "score": 0.1071,
   "ticks": 133,
   "health": 0.0,
   "died": true,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00088,
   "slowest_decision": 0.00098,
   "commands": [
    "get 7",
    "get 2",
    "home",
    "get 6 glass",
    "home glass [no route]",
    "home True glass [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.6065,
 "deaths": 1,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00092,
 "slowest_decision": 0.00109,
 "reflex_mean": 0.4739,
 "gap_to_reflex": 0.1326,
 "gap_interval": [
  0.0387,
  0.2348
 ],
 "ahead_level_behind": [
  5,
  5,
  0
 ]
}

# The task

The program will play the glass task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.