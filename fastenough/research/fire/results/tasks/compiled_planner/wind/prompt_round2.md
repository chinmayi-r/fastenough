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
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.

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

What you did so far:
  nothing yet

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item):
14 ==##############
13 ==#####=========
12 ================
11 ================
10 ................
 9 ................
 8 .......4........
 7 .........R......
 6 .06.............
 5 ######....######
 4 ......1.........
 3 ................
 2 ....5.......F...
 1 ....2.3.........
 0 .............7..

Options:
A. get item 5 (worth 8.0 now; about 42 ticks)
B. get item 7 (worth 8.0 now; about 54 ticks)
C. get item 2 (worth 5.0 now; about 46 ticks)
D. get item 0 (worth 2.0 now; about 38 ticks)
E. get item 1 (worth 2.0 now; about 26 ticks)
F. get item 4 (worth 2.0 now; about 14 ticks)
G. get item 6 (worth 2.0 now; about 34 ticks)
H. get item 3 (worth 1.0 now; about 38 ticks)
I. wait 10 ticks

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.733, ended at tick 274 with health 100; 12 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 3 (worth 1.0 now; about 38 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.700)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (7, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (13, 0): worth 7.2 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 45 ticks; 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 41 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 18 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 18 ticks

Decision 3
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 4.3 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 27 ticks; 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 10 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 2.7 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 17 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 58 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 58 ticks

Decision 5
Time: tick 122; at most 378 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 38 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 38 ticks

Decision 6
Time: tick 160; at most 340 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 34 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.732)
Result: ok, 34 ticks

Decision 7
Time: tick 194; at most 306 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (3, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 22 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 22 ticks

Decision 8
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 21 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 21 ticks

Decision 9
Time: tick 237; at most 263 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (6, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 10
Time: tick 247; at most 253 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (6, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 11
Time: tick 257; at most 243 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (6, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 12
Time: tick 267; at most 233 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 50 % burns now.
You: cell (6, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: episode over, 7 ticks

## Room 101: final score 0.969, ended at tick 423 with health 0; 10 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 32.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 7 (worth 5.0 now; about 50 ticks) (expected final score 0.930; letting the simple rule finish from here: 0.852)
Result: ok, 48 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 18 ticks) (expected final score 0.930; letting the simple rule finish from here: 0.805)
Result: ok, 18 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 58 ticks) (expected final score 0.930; letting the simple rule finish from here: 0.930)
Result: ok, 58 ticks

Decision 4
Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 22 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 22 ticks

Decision 5
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (4, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 58 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 58 ticks

Decision 6
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (14, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 66 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.958)
Result: ok, 66 ticks

Decision 7
Time: tick 270; at most 230 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (1, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 29.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 10 ticks

Decision 8
Time: tick 280; at most 220 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (1, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 31.0; about 17 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 17 ticks

Decision 9
Time: tick 297; at most 203 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 86 ticks

Decision 10
Time: tick 383; at most 117 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (12, 3), health 52 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 31.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 1.0; no fire-free route, time unknown) (expected final score 0.977; letting the simple rule finish from here: 0.969)
Result: episode over, 40 ticks

## Room 102: final score 0.828, ended at tick 500 with health 100; 40 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 0 (worth 5.0 now; about 30 ticks) (expected final score 0.536; letting the simple rule finish from here: 0.530)
Result: ok, 28 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 1): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 18 ticks) (expected final score 0.714; letting the simple rule finish from here: 0.552)
Result: ok, 22 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (6, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 22 ticks) (expected final score 0.788; letting the simple rule finish from here: 0.629)
Result: ok, 22 ticks

Decision 4
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 1.7 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 42 ticks; 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 34 ticks) (expected final score 0.825; letting the simple rule finish from here: 0.757)
Result: ok, 34 ticks

Decision 5
Time: tick 106; at most 394 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.3 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 8 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 10 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 6
Time: tick 116; at most 384 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 38 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 38 ticks

Decision 7
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 1.2 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 20 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 21 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 21 ticks

Decision 8
Time: tick 175; at most 325 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 9
Time: tick 185; at most 315 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 10
Time: tick 195; at most 305 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 11
Time: tick 205; at most 295 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 12
Time: tick 215; at most 285 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 13
Time: tick 225; at most 275 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 14
Time: tick 235; at most 265 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 15
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 16
Time: tick 255; at most 245 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 17
Time: tick 265; at most 235 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 18
Time: tick 275; at most 225 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 19
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 20
Time: tick 295; at most 205 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 21
Time: tick 305; at most 195 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 22
Time: tick 315; at most 185 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 23
Time: tick 325; at most 175 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 24
Time: tick 335; at most 165 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 25
Time: tick 345; at most 155 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 287. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

(15 later decisions not shown)

## Room 103: final score 0.595, ended at tick 222 with health 8; 7 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 7 (worth 8.0 now; about 58 ticks) (expected final score 0.223; letting the simple rule finish from here: 0.122)
Result: ok, 56 ticks

Decision 2
Time: tick 56; at most 444 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 17 cells away, about 73 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 10 ticks) (expected final score 0.223; letting the simple rule finish from here: 0.223)
Result: ok, 10 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 17 cells away, about 73 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 34 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 34 ticks

Decision 4
Time: tick 100; at most 400 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 14 ticks) (expected final score 0.595; letting the simple rule finish from here: 0.595)
Result: ok, 14 ticks

Decision 5
Time: tick 114; at most 386 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (6, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 53 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 8 ticks

Decision 6
Time: tick 122; at most 378 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (7, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 22.0; no fire-free route, time unknown) (expected final score 0.595; letting the simple rule finish from here: 0.000)
Result: ok, 33 ticks

Decision 7
Time: tick 155; at most 345 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (7, 11), health 52 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.595; letting the simple rule finish from here: 0.595)
Result: episode over, 67 ticks

## Room 104: final score 0.849, ended at tick 500 with health 100; 33 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 0 (worth 2.0 now; about 46 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.803)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (14, 1): worth 4.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 48 ticks; 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 42 ticks) (expected final score 0.847; letting the simple rule finish from here: 0.780)
Result: ok, 42 ticks

Decision 3
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.6 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 6 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 18 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 18 ticks

Decision 4
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 5
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 42 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.848)
Result: ok, 42 ticks

Decision 6
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (3, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 22 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 22 ticks

Decision 7
Time: tick 202; at most 298 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 38 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 38 ticks

Decision 8
Time: tick 240; at most 260 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 28.0; about 13 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 13 ticks

Decision 9
Time: tick 253; at most 247 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 10
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 11
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 12
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 13
Time: tick 293; at most 207 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 14
Time: tick 303; at most 197 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 15
Time: tick 313; at most 187 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 16
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 17
Time: tick 333; at most 167 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 18
Time: tick 343; at most 157 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 19
Time: tick 353; at most 147 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 20
Time: tick 363; at most 137 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 21
Time: tick 373; at most 127 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 22
Time: tick 383; at most 117 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 23
Time: tick 393; at most 107 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 24
Time: tick 403; at most 97 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 25
Time: tick 413; at most 87 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

(8 later decisions not shown)

## Room 105: final score 0.372, ended at tick 179 with health 20; 5 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.186; letting the simple rule finish from here: 0.186)
Result: ok, 14 ticks

Decision 2
Time: tick 14; at most 486 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks) (expected final score 0.186; letting the simple rule finish from here: 0.186)
Result: ok, 17 ticks

Decision 3
Time: tick 31; at most 469 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 16 cells away, about 74 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 8.0 now; about 54 ticks) (expected final score 0.186; letting the simple rule finish from here: 0.186)
Result: ok, 54 ticks

Decision 4
Time: tick 85; at most 415 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (9, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 8.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (9, 3): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected final score 0.372; letting the simple rule finish from here: 0.186)
Result: ok, 45 ticks

Decision 5
Time: tick 130; at most 370 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (8, 11), health 74 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (9, 3): worth 6.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 38 ticks; no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.372; letting the simple rule finish from here: 0.372)
Result: episode over, 49 ticks

## Room 106: final score 0.476, ended at tick 199 with health 0; 7 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.357)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 62 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 16 ticks

Decision 3
Time: tick 26; at most 474 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (7, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (9, 9): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (14, 6): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 42 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 42 ticks

Decision 4
Time: tick 68; at most 432 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 26 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 26 ticks

Decision 5
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (10, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 10.0; about 17 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 17 ticks

Decision 6
Time: tick 111; at most 389 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 66 ticks

Decision 7
Time: tick 177; at most 323 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (12, 3), health 42 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 0): worth 0.4 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 19 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, walking through fire (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: episode over, 22 ticks

## Room 107: final score 0.895, ended at tick 304 with health 50; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 46 ticks) (expected final score 0.763; letting the simple rule finish from here: 0.763)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 34 ticks) (expected final score 0.697; letting the simple rule finish from here: 0.684)
Result: ok, 34 ticks

Decision 3
Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 42 ticks) (expected final score 0.887; letting the simple rule finish from here: 0.763)
Result: ok, 42 ticks

Decision 4
Time: tick 120; at most 380 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (14, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.5 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 26 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 14 ticks) (expected final score 0.902; letting the simple rule finish from here: 0.902)
Result: ok, 14 ticks

Decision 5
Time: tick 134; at most 366 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.2 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 12 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 26 ticks) (expected final score 0.882; letting the simple rule finish from here: 0.865)
Result: ok, 26 ticks

Decision 6
Time: tick 160; at most 340 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 41 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 38 ticks) (expected final score 0.895; letting the simple rule finish from here: 0.882)
Result: ok, 38 ticks

Decision 7
Time: tick 198; at most 302 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (13, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 17.0; about 21 ticks) (expected final score 0.908; letting the simple rule finish from here: 0.908)
Result: ok, 21 ticks

Decision 8
Time: tick 219; at most 281 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 17.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.895; letting the simple rule finish from here: 0.895)
Result: ok, 66 ticks

Decision 9
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (12, 3), health 76 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 17.0 of 19.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 284. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 1.0; no fire-free route, time unknown) (expected final score 0.895; letting the simple rule finish from here: 0.895)
Result: episode over, 19 ticks

## Room 108: final score 0.667, ended at tick 224 with health 0; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 18 ticks) (expected final score 0.856; letting the simple rule finish from here: 0.856)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.333)
Result: ok, 22 ticks

Decision 3
Time: tick 42; at most 458 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 10 ticks) (expected final score 0.651; letting the simple rule finish from here: 0.651)
Result: ok, 10 ticks

Decision 4
Time: tick 52; at most 448 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 1.7 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 43 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 58 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: no route, 16 ticks

Decision 5
Time: tick 68; at most 432 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (0, 3): worth 1.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 27 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 26 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: ok, 26 ticks

Decision 6
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 1 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 30 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: ok, 30 ticks

Decision 7
Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (11, 4): worth 6.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 41 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 13 ticks) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: ok, 13 ticks

Decision 8
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (11, 4): worth 4.5 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 28 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6, walking through fire (worth 4.5 now; no fire-free route, time unknown) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: ok, 70 ticks

Decision 9
Time: tick 207; at most 293 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (10, 3), health 34 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 0.0, not banked yet. Banked so far: 22.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 0.0; no fire-free route, time unknown) (expected final score 0.667; letting the simple rule finish from here: 0.667)
Result: episode over, 17 ticks

## Room 109: final score 0.893, ended at tick 217 with health 82; 8 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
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
Chose: get item 7 (worth 8.0 now; about 54 ticks) (expected final score 0.473; letting the simple rule finish from here: 0.473)
Result: ok, 52 ticks

Decision 2
Time: tick 52; at most 448 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (2, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 34 ticks) (expected final score 0.446; letting the simple rule finish from here: 0.357)
Result: ok, 34 ticks

Decision 3
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 41 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 10 ticks) (expected final score 0.670; letting the simple rule finish from here: 0.670)
Result: ok, 10 ticks

Decision 4
Time: tick 96; at most 404 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 1.7 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 42 ticks; no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1, walking through fire (worth 2.0 now; no fire-free route, time unknown) (expected final score 0.848; letting the simple rule finish from here: 0.000)
Result: ok, 50 ticks

Decision 5
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (2, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 138. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (10, 9): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 22 ticks) (expected final score 0.893; letting the simple rule finish from here: 0.893)
Result: ok, 22 ticks

Decision 6
Time: tick 168; at most 332 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (1, 9), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 138. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (10, 9): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 10 ticks) (expected final score 0.893; letting the simple rule finish from here: 0.893)
Result: ok, 10 ticks

Decision 7
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (1, 9), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 138. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (10, 9): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 25.0; about 13 ticks) (expected final score 0.893; letting the simple rule finish from here: 0.893)
Result: ok, 13 ticks

Decision 8
Time: tick 191; at most 309 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (1, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 25.0 of 28.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 138. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (10, 9): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.893; letting the simple rule finish from here: 0.893)
Result: episode over, 26 ticks

# The previous round's program

```python
import heapq
import math

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = 1e9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.skip_fire = set()   # through-fire gets that failed
        self.home_fire_failed = False
        self.prev_burning = None
        self.prev_wd = None
        self.prev_tick = None
        self.sum_adv = 1.2       # prior: 0.04 sideways cells per tick
        self.sum_dt = 30.0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            self._note_result(obs)
        except Exception:
            pass
        try:
            return self._decide(obs)
        except Exception:
            try:
                return self._fallback(obs)
            except Exception:
                return None

    def _note_result(self, obs):
        last, res = obs.get("last_command"), obs.get("last_result")
        if not last or not res or res.get("done"):
            return
        kind = last[0]
        if kind == "get" and len(last) >= 2:
            k = last[1]
            if len(last) >= 3 and last[2] is True:
                self.skip_fire.add(k)
            else:
                self.skip.add(k)
        elif kind == "home":
            if len(last) >= 2 and last[1] is True:
                self.home_fire_failed = True

    def _fallback(self, obs):
        if obs.get("bag"):
            h = obs.get("home")
            if h and h.get("ticks") is not None:
                return ("home",)
            if self.home_fire_failed:
                return None
            return ("home", True)
        todo = [i for i in obs.get("items", [])
                if i.get("where") == "floor" and (i.get("value") or 0) > 0
                and i["id"] not in self.skip and i.get("cells_away") is not None
                and i.get("kind", "item") != "person"]
        if not todo:
            return None
        best = max(todo, key=lambda i: (i["value"], -(i.get("ticks_to_get") or 0)))
        return ("get", best["id"])

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _fire_dist(sources, domain, vec, strength):
        dist = {}
        h = []
        for c in sources:
            dist[c] = 0.0
            h.append((0.0, c))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in domain:
                    continue
                if vec != (0, 0) and (dx, dy) == vec:
                    step = 1.0 / strength
                elif vec != (0, 0) and (-dx, -dy) == vec:
                    step = strength
                else:
                    step = 1.0
                nd = d + step
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    @staticmethod
    def _cross(starts, cells, burning):
        """(burning cells crossed, steps) from the start set to every cell."""
        dist = {}
        h = []
        for c in starts:
            d = (1 if c in burning else 0, 0)
            if d < dist.get(c, (INF, INF)):
                dist[c] = d
                h.append((d, c))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, (INF, INF)):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in cells:
                    continue
                nd = (d[0] + (1 if n in burning else 0), d[1] + 1)
                if nd < dist.get(n, (INF, INF)):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    # ------------------------------------------------------------------- main
    def _decide(self, obs):
        tick = obs["tick"]
        ticks_left = obs.get("ticks_left", 500 - tick)
        grid = obs["grid"]
        safe_from = grid.get("safe_rows_from", 11)
        open_ = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        walls = set(tuple(c) for c in grid.get("walls", []))
        domain = (open_ | burning) - walls

        w = obs.get("wind")
        if w:
            vec = tuple(w.get("vector") or (0, 0))
            strength = float(w.get("strength") or 1.0)
            turned = bool(w.get("turned"))
            earliest = w.get("earliest")
        else:
            vec, strength, turned, earliest = (0, 0), 1.0, True, None
        if strength <= 0:
            strength = 1.0

        # fire field and speed estimate
        wd = self._fire_dist(burning, domain, vec, strength) if burning else {}
        if self.prev_tick is not None and tick > self.prev_tick and self.prev_wd is not None \
                and self.prev_burning:
            dt = tick - self.prev_tick
            s_old = self.sum_adv / self.sum_dt
            cap = 4.0 + 2.0 * s_old * dt
            new = burning - self.prev_burning
            advs = [self.prev_wd[c] for c in new if c in self.prev_wd and self.prev_wd[c] <= cap]
            self.sum_adv += max(advs) if advs else 0.0
            self.sum_dt += dt
        self.prev_burning = set(burning)
        self.prev_wd = wd
        self.prev_tick = tick
        s = min(0.3, max(0.01, self.sum_adv / self.sum_dt))
        sp = s * 1.3

        Tf = {}
        for c, d in wd.items():
            Tf[c] = tick + d / sp
        if not turned and burning and vec != (0, 0):
            wdi = self._fire_dist(burning, domain, (0, 0), 1.0)
            e0 = earliest if earliest is not None else tick
            for c, d in wdi.items():
                t2 = max(tick + d / sp, e0)
                if t2 < Tf.get(c, INF):
                    Tf[c] = t2
        for c in burning:
            Tf[c] = tick

        # predicted end of episode
        share = obs.get("burning_share") or 0.0
        end_share = obs.get("end_share") or 0.5
        floor_total = len(burning) / share if share > 0.001 else max(1, len(domain))
        target = end_share * floor_total
        T_end = tick + ticks_left
        if wd:
            times = sorted(tick + d / s for d in wd.values())
            k = int(math.ceil(target)) - 1
            if 0 <= k < len(times):
                T_end = min(T_end, tick + (times[k] - tick) * 0.85)

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        bag = obs.get("bag") or []
        bag_val = obs.get("bag_value") or 0.0
        health = obs.get("health", 100)
        total = obs.get("total_value") or 1.0
        home = obs.get("home") or {}
        home_ok = home.get("ticks") is not None
        in_fire = bool(robot.get("in_fire"))
        in_safe = bool(robot.get("in_safe"))

        # ---- bag in danger: go home now
        if bag:
            if in_safe:
                return ("drop",)
            if health < 25 or in_fire:
                if home_ok:
                    return ("home",)
                return None if self.home_fire_failed else ("home", True)
            if not home_ok:
                return None if self.home_fire_failed else ("home", True)

        # ---- forward earliest arrival, fire-free and ahead of predicted fire
        E = {rc: tick}
        h = [(tick, rc)]
        while h:
            t, c = heapq.heappop(h)
            if t > E.get(c, INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in open_ or n in burning:
                    continue
                nt = t + 4
                if nt >= Tf.get(n, INF):
                    continue
                if nt < E.get(n, INF):
                    E[n] = nt
                    heapq.heappush(h, (nt, n))

        # ---- backward latest time to stand on a cell and still bank
        L = {}
        h = []
        base = T_end - 10
        for c in open_:
            if c[1] >= safe_from and c not in burning:
                v = min(base, Tf.get(c, INF) - 5)
                L[c] = v
                h.append((-v, c))
        heapq.heapify(h)
        while h:
            nv, c = heapq.heappop(h)
            v = -nv
            if v < L.get(c, -INF):
                continue
            for dx, dy in N4:
                n = (c[0] + dx, c[1] + dy)
                if n not in open_ or n in burning:
                    continue
                cand = min(Tf.get(n, INF) - 1, v - 4)
                if cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(h, (-cand, n))

        items = [i for i in obs.get("items", [])
                 if i.get("where") == "floor" and (i.get("value") or 0) > 0.01
                 and i.get("kind", "item") != "person"]

        def v_at(it, td):
            start = it.get("start") or it.get("value") or 0.0
            rate = 0.02 * start
            ic = tuple(it["cell"])
            if it.get("burning") or ic in burning:
                return max(0.0, it["value"] - rate * (td - tick))
            tfi = Tf.get(ic, INF)
            if tfi < td:
                return max(0.0, it["value"] - rate * (td - tfi))
            return it["value"]

        # ---- fire-free candidates that keep the bag safe
        best, best_score = None, -1.0
        fallback, fb_score = None, -1.0
        best_free_v = 0.0
        for it in items:
            if it["id"] in self.skip or it.get("cells_away") is None:
                continue
            ic = tuple(it["cell"])
            tfi = Tf.get(ic, INF)
            chosen = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (ic[0] + dx, ic[1] + dy)
                    if p not in E:
                        continue
                    td = E[p] + 10
                    if td > Tf.get(p, INF):
                        continue
                    vp = v_at(it, td)
                    margin = 6 + 40.0 * (bag_val + vp) / total
                    if not bag:
                        margin = 4 + 20.0 * vp / total
                    slack = L.get(p, -INF) - td
                    if slack >= margin and (chosen is None or td < chosen[0]):
                        chosen = (td, p, vp, slack)
            ttg = it.get("ticks_to_get") or 40
            fsc = it["value"] / (ttg + 15.0)
            if fsc > fb_score:
                fb_score, fallback = fsc, it
            if chosen is None:
                continue
            td, p, vp, slack = chosen
            if vp <= 0.05:
                continue
            best_free_v = max(best_free_v, vp)
            threat = max(0.0, tfi - tick)
            urg = 1.0 + 1.5 * math.exp(-max(0.0, slack) / 40.0) + math.exp(-threat / 50.0)
            score = vp * urg / ((td - tick) + 15.0)
            if score > best_score:
                best_score, best = score, it

        # ---- through-fire candidates (only with an empty bag)
        fire_pick = None
        if not bag and items:
            crossR = self._cross([rc], domain, burning)
            safe_cells = [c for c in domain if c[1] >= safe_from]
            crossS = self._cross(safe_cells, domain, burning)
            fbest, fsc_best, any_fire = None, -1.0, None
            for it in items:
                if it["id"] in self.skip_fire:
                    continue
                if it.get("cells_away") is not None and it["id"] not in self.skip:
                    continue  # fire-free route exists, handled above
                ic = tuple(it["cell"])
                bestn = None
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        p = (ic[0] + dx, ic[1] + dy)
                        if p in crossR and p in crossS:
                            n = crossR[p][0] + crossS[p][0]
                            steps = crossR[p][1] + crossS[p][1]
                            extra = 20 if p in burning else 0
                            key = (n, steps, extra)
                            if bestn is None or key < bestn:
                                bestn = key
                if bestn is None:
                    continue
                need = 8.0 * bestn[0] * 1.5 + bestn[2] + 15
                val = it["value"]
                if val <= 0.2:
                    continue
                if any_fire is None or val > any_fire["value"]:
                    any_fire = it
                if need <= health:
                    sc = val / (1.0 + bestn[0])
                    if sc > fsc_best:
                        fsc_best, fbest = sc, it
            if fbest is not None and fbest.get("burning") and best is not None \
                    and fbest["value"] >= 2.0 * best_free_v:
                return ("get", fbest["id"], True)
            fire_pick = fbest if fbest is not None else any_fire

        if best is not None:
            return ("get", best["id"])

        if bag:
            return ("home",) if home_ok else (None if self.home_fire_failed else ("home", True))

        # empty bag: nothing is at risk, so try what remains
        if fallback is not None:
            return ("get", fallback["id"])
        if fire_pick is not None:
            return ("get", fire_pick["id"], True)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/wind/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.7129,
   "score": 0.8065,
   "ticks": 274,
   "health": 8.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00152,
   "slowest_decision": 0.00241,
   "commands": [
    "get 4",
    "get 5",
    "get 3",
    "get 7",
    "get 0",
    "home",
    "get 2 True",
    "home True [episode over]"
   ]
  },
  "111": {
   "reflex": 0.4,
   "score": 0.56,
   "ticks": 189,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.0017,
   "slowest_decision": 0.00226,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "home",
    "get 0 [no route]",
    "get 0 True",
    "home True",
    "get 1 True [episode over]"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 0.9286,
   "ticks": 217,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00168,
   "slowest_decision": 0.00247,
   "commands": [
    "get 3",
    "get 6",
    "get 7",
    "get 4",
    "get 2",
    "get 5",
    "get 1",
    "home"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.7838,
   "ticks": 263,
   "health": 32.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00162,
   "slowest_decision": 0.00245,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "get 4",
    "get 3",
    "home",
    "get 5",
    "drop",
    "get 1 True [episode over]"
   ]
  },
  "114": {
   "reflex": 0.2963,
   "score": 0.3333,
   "ticks": 147,
   "health": 78.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00177,
   "slowest_decision": 0.00245,
   "commands": [
    "get 6",
    "get 1",
    "home",
    "get 0",
    "home",
    "get 3 True [episode over]"
   ]
  },
  "115": {
   "reflex": 0.2581,
   "score": 0.3226,
   "ticks": 171,
   "health": 20.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.0017,
   "slowest_decision": 0.00241,
   "commands": [
    "get 0",
    "get 7",
    "home",
    "get 4 [no route]",
    "get 4 True",
    "home True [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.7222,
   "ticks": 220,
   "health": 64.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00179,
   "slowest_decision": 0.0038,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "get 6",
    "home",
    "get 5 [no route]",
    "get 5 True",
    "home True [episode over]"
   ]
  },
  "117": {
   "reflex": 0.9167,
   "score": 0.9933,
   "ticks": 365,
   "health": 44.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00177,
   "slowest_decision": 0.00239,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "get 0",
    "get 7",
    "get 5",
    "home",
    "get 3",
    "home",
    "get 2",
    "home True"
   ]
  },
  "118": {
   "reflex": 0.66,
   "score": 0.4136,
   "ticks": 252,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00159,
   "slowest_decision": 0.00232,
   "commands": [
    "get 0",
    "get 5",
    "get 1",
    "get 4",
    "home",
    "get 7 True",
    "home True",
    "get 3 True [episode over]"
   ]
  },
  "119": {
   "reflex": 0.6429,
   "score": 0.6786,
   "ticks": 254,
   "health": 44.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00188,
   "slowest_decision": 0.00293,
   "commands": [
    "get 1",
    "get 7",
    "get 2",
    "home",
    "get 0",
    "home",
    "get 3 True [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.6542,
 "deaths": 2,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.0017,
 "slowest_decision": 0.0038,
 "reflex_mean": 0.6159,
 "gap_to_reflex": 0.0383,
 "gap_interval": [
  -0.0383,
  0.0965
 ],
 "ahead_level_behind": [
  7,
  2,
  1
 ]
}

# The task

The program will play the wind task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.