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
"take_ticks", "spray_ticks", "put_out", "cells_away"}` (`cells_away` is the walk to it, 0 once held, None if no
fire-free route). A spray puts out every burning cell within `radius` of the cell aimed at, for good: those cells are
burnt out, never burn again and no longer hurt the robot or drain items. They still count as burnt floor for the end
of the episode.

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

# Recorded games of the slow agent on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.000, ended at tick 234 with health 0; 4 decisions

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
Chose: get item 5 (worth 8.0 now; about 42 ticks), after 3.4 s of thinking (35 ticks standing)
Result: ok, 40 ticks

Decision 2
Time: tick 75; at most 425 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 1.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 6 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 10 ticks), after 4.2 s of thinking (42 ticks standing)
Result: ok, 10 ticks

Decision 3
Time: tick 127; at most 373 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks), after 5.3 s of thinking (53 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 194; at most 306 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (5, 2), health 80 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 143. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (6, 1): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 47 ticks; 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 15.0; no fire-free route, time unknown), after 3.0 s of thinking (30 ticks standing)
Result: episode over, 10 ticks

## Room 101: final score 0.750, ended at tick 427 with health 100; 9 decisions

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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 2.0 s of thinking (20 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 40; at most 460 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 2.4 s of thinking (24 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks), after 3.4 s of thinking (34 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 10 ticks), after 5.9 s of thinking (59 ticks standing)
Result: ok, 10 ticks

Decision 5
Time: tick 207; at most 293 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 3.3 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 33 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 19.0; about 21 ticks), after 5.7 s of thinking (57 ticks standing)
Result: ok, 21 ticks

Decision 6
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 62 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 62 ticks

Decision 7
Time: tick 353; at most 147 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 19.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 5 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 5 ticks

Decision 8
Time: tick 365; at most 135 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 9
Time: tick 381; at most 119 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 32.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 105. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown), after 5.5 s of thinking (56 ticks standing)
Result: (the episode ended first)

## Room 102: final score 0.000, ended at tick 134 with health 0; 3 decisions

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
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 2
Time: tick 16; at most 484 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 30 ticks), after 4.8 s of thinking (48 ticks standing)
Result: ok, 28 ticks

Decision 3
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (8, 3), health 84 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.5, not banked yet. Banked so far: 0.0 of 29.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 1): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (10, 2): worth 0.9 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 22 ticks; 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 22 ticks), after 5.1 s of thinking (51 ticks standing)
Result: (the episode ended first)

## Room 103: final score 0.216, ended at tick 222 with health 14; 4 decisions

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
Chose: get item 0 (worth 8.0 now; about 30 ticks), after 1.7 s of thinking (17 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 45; at most 455 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (8, 3), health 80 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 49 ticks), after 6.3 s of thinking (63 ticks standing)
Result: no route, 12 ticks

Decision 3
Time: tick 120; at most 380 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (7, 5), health 80 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 6.7 s of thinking (68 ticks standing)
Result: ok, 29 ticks

Decision 4
Time: tick 217; at most 283 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 49 % burns now.
You: cell (7, 11), health 24 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 37.0.
Wind: blowing NORTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (5, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 6.0 s of thinking (61 ticks standing)
Result: (the episode ended first)

## Room 104: final score 0.788, ended at tick 500 with health 100; 10 decisions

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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.7 s of thinking (17 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 37; at most 463 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 18 ticks), after 1.6 s of thinking (17 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 2.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 20 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 2.2 s of thinking (23 ticks standing)
Result: ok, 18 ticks

Decision 4
Time: tick 113; at most 387 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 17 ticks), after 5.9 s of thinking (60 ticks standing)
Result: ok, 17 ticks

Decision 5
Time: tick 190; at most 310 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks), after 1.8 s of thinking (19 ticks standing)
Result: ok, 30 ticks

Decision 6
Time: tick 239; at most 261 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (11, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 16.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 14 ticks), after 3.5 s of thinking (36 ticks standing)
Result: ok, 14 ticks

Decision 7
Time: tick 289; at most 211 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (12, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 16.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 15 cells away, about 70 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 7.0; about 9 ticks), after 2.5 s of thinking (25 ticks standing)
Result: ok, 9 ticks

Decision 8
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 23.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 50 ticks), after 2.9 s of thinking (29 ticks standing)
Result: ok, 50 ticks

Decision 9
Time: tick 402; at most 98 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (3, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 23.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 3.0; about 9 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 9 ticks

Decision 10
Time: tick 418; at most 82 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 26.0 of 33.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 215. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 8.5 s of thinking (86 ticks standing)
Result: (the episode ended first)

## Room 105: final score 0.186, ended at tick 179 with health 94; 4 decisions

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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 1.2 s of thinking (12 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 26; at most 474 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 6.3 s of thinking (63 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 89; at most 411 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks), after 2.2 s of thinking (23 ticks standing)
Result: ok, 17 ticks

Decision 4
Time: tick 129; at most 371 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 2 at (9, 3): worth 6.2 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 39 ticks; no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 3.9 s of thinking (40 ticks standing)
Result: episode over, 10 ticks

## Room 106: final score 0.381, ended at tick 222 with health 36; 4 decisions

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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 2.2 s of thinking (23 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 51; at most 449 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 5.2 s of thinking (53 ticks standing)
Result: ok, 78 ticks

Decision 4
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (12, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 21.0.
Wind: blowing WEST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. It turned at tick 196. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (3, 0): worth 2.4 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 40 ticks; no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (9, 9): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (11, 0): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (2, 1): worth 0.5 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 26 ticks; no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 5.0; no fire-free route, time unknown), after 4.2 s of thinking (43 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.650, ended at tick 304 with health 60; 5 decisions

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
Chose: get item 5 (worth 8.0 now; about 46 ticks), after 3.0 s of thinking (30 ticks standing)
Result: ok, 44 ticks

Decision 2
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 7.4, not banked yet. Banked so far: 0.0 of 19.0.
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
Chose: get item 4 (worth 5.0 now; about 38 ticks), after 2.8 s of thinking (29 ticks standing)
Result: ok, 38 ticks

Decision 3
Time: tick 141; at most 359 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (11, 3), health 72 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 12.4, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.1 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 5 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 12.4; about 49 ticks), after 5.0 s of thinking (51 ticks standing)
Result: no route, 12 ticks

Decision 4
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (8, 3), health 72 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 12.4, not banked yet. Banked so far: 0.0 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (9, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 12.4; no fire-free route, time unknown), after 3.4 s of thinking (34 ticks standing)
Result: ok, 37 ticks

Decision 5
Time: tick 275; at most 225 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (8, 11), health 60 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.4 of 19.0.
Wind: blowing SOUTH (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 48 ticks; no fire-free route to it
  item 1 at (2, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 0.3 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 14 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 34 ticks), after 2.8 s of thinking (29 ticks standing)
Result: (the episode ended first)

## Room 108: final score 0.000, ended at tick 226 with health 4; 5 decisions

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
Chose: get item 7 (worth 8.0 now; about 18 ticks), after 1.8 s of thinking (18 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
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
Chose: get item 6 (worth 8.0 now; about 46 ticks), after 4.3 s of thinking (43 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 81; at most 419 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.6 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 14 ticks; no fire-free route to it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks), after 3.3 s of thinking (34 ticks standing)
Result: ok, 22 ticks

Decision 4
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 4.5 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 28 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 10 ticks), after 7.7 s of thinking (78 ticks standing)
Result: ok, 10 ticks

Decision 5
Time: tick 225; at most 275 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 49 % burns now.
You: cell (14, 7), health 6 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.1, not banked yet. Banked so far: 0.0 of 33.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 13.1; about 25 ticks), after 2.5 s of thinking (26 ticks standing)
Result: (the episode ended first)

## Room 109: final score 0.000, ended at tick 120 with health 0; 3 decisions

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
Chose: get item 3 (worth 2.0 now; about 14 ticks), after 5.6 s of thinking (57 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 8), health 98 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 66 ticks), after 4.4 s of thinking (44 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 115; at most 385 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (9, 8), health 10 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Wind: blowing EAST (rows count up to the north, columns to the east). The fire spreads 3 times faster downwind and 3 times slower upwind. At a tick you are not told, between 100 and 300, it turns to a new direction. Embers fly 3 cells downwind (over walls too): each burning cell lights one there with chance 0.01 per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 17 ticks), after 3.8 s of thinking (38 ticks standing)
Result: (the episode ended first)

# The previous round's program

```python
"""Wind-task program: fire-arrival model (wind, embers, unknown turn), adaptive spread speed,
safety-checked trips, banking by default with cautious batching, limited fire crossing."""

import math
import heapq
from collections import deque

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = float(costs.get("ticks_per_cell", 4))
        self.pick_t = float(costs.get("pick_ticks", 10))
        self.drop_t = float(costs.get("drop_ticks", 5))
        self.item_loss = float(costs.get("item_loss_per_tick", 0.02))
        self.hloss = float(costs.get("health_loss_per_tick", 2.0))
        self.end_share = float(self.rules.get("end_share", 0.5) or 0.5)
        self.base = 12.0
        self.prev = None
        self.hist = []
        self.skip = {}
        self.zero_fail = 0
        self.cells = set()
        self.burning = set()
        self.safe_from = 11

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                return ("home",) if h.get("ticks") is not None else ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and (i.get("value") or 0) > 0
                    and i.get("cells_away") is not None and i.get("kind", "item") != "person"]
            if todo:
                best = max(todo, key=lambda i: (i["value"], -(i.get("ticks_to_get") or 0)))
                return ("get", best["id"])
            if any(i.get("where") == "floor" and (i.get("value") or 0) > 0 for i in obs.get("items", [])):
                return ("wait", 10)
            return None
        except Exception:
            return None

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = int(obs.get("tick") or 0)
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            if last[0] == "get" and len(last) > 1:
                self.skip[last[1]] = tick + 25
            if not res.get("ticks"):
                self.zero_fail += 1
            else:
                self.zero_fail = 0
        else:
            self.zero_fail = 0
        if self.zero_fail >= 3:
            self.zero_fail = 0
            return ("wait", 5)

        g = obs["grid"]
        self.burning = set(tuple(c) for c in (g.get("burning") or []))
        self.cells = set(tuple(c) for c in (g.get("open") or [])) | self.burning
        self.safe_from = int(g.get("safe_rows_from", 11))

        T = self._fire_times(obs, tick)
        dl = self._deadline(obs, tick, T)

        robot = tuple(obs["robot"]["cell"])
        health = float(obs.get("health") or 0)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]
        total = float(obs.get("total_value") or 1.0) or 1.0
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        if obs.get("bag"):
            return self._with_bag(obs, tick, T, dl, robot, items, total, home_ticks)
        return self._empty(obs, tick, T, dl, robot, items, total, health)

    # ------------------------------------------------------------------ fire model
    def _dijkstra(self, vec, s, ember, jump, base):
        T = {c: INF for c in self.cells}
        h = []
        for c in self.burning:
            if c in T:
                T[c] = 0.0
                h.append((0.0, c))
        heapq.heapify(h)
        cap = 1000.0
        while h:
            t, c = heapq.heappop(h)
            if t > T[c] or t > cap:
                continue
            i, j = c
            for di, dj in DIRS:
                n = (i + di, j + dj)
                if n not in T:
                    continue
                if vec is not None:
                    dot = di * vec[0] + dj * vec[1]
                    cost = base / s if dot > 0 else (base * s if dot < 0 else base)
                else:
                    cost = base
                nt = t + cost
                if nt < T[n]:
                    T[n] = nt
                    heapq.heappush(h, (nt, n))
            if vec is not None and ember > 0 and jump > 0:
                n = (i + vec[0] * jump, j + vec[1] * jump)
                if n in T:
                    nt = t + 1.0 / ember
                    if nt < T[n]:
                        T[n] = nt
                        heapq.heappush(h, (nt, n))
        return T

    def _fire_times(self, obs, tick):
        w = obs.get("wind")
        vec, s, ember, jump, iso_off = None, 1.0, 0.0, 0, None
        if isinstance(w, dict) and w.get("vector") is not None:
            v = w["vector"]
            vec = (int(round(v[0])), int(round(v[1])))
            if vec == (0, 0):
                vec = None
            s = max(1.0, float(w.get("strength") or 1.0))
            ember = float(w.get("ember") or 0.0)
            jump = int(w.get("jump") or 0)
            latest = w.get("latest")
            if not w.get("turned") and latest is not None and tick < float(latest):
                iso_off = max(0.0, float(w.get("earliest") or 0) - tick)

        # calibrate spread speed against what actually burned
        if self.prev is not None:
            t0, vals = self.prev
            dt = tick - t0
            if dt >= 15:
                act = len(self.burning)
                if act >= 3:
                    pred = sum(1 for x in vals if x <= dt)
                    f = ((pred + 1.0) / (act + 1.0)) ** 0.5
                    f = min(1.4, max(0.7, f))
                    self.base = min(40.0, max(3.0, self.base * f))
                self.prev = None

        Tw = self._dijkstra(vec, s, ember, jump, self.base)
        if iso_off is not None:
            Ti = self._dijkstra(None, 1.0, 0.0, 0, self.base * 0.8)
            T = {c: min(Tw[c], iso_off + Ti[c]) for c in Tw}
        else:
            T = Tw
        if self.prev is None and self.burning:
            self.prev = (tick, list(T.values()))
        return T

    def _deadline(self, obs, tick, T):
        tl = obs.get("ticks_left")
        dl = float(tick + tl) if tl is not None else 500.0
        share = float(obs.get("burning_share") or 0.0)
        es = float(obs.get("end_share") or self.end_share)
        self.hist.append((tick, share))
        for t0, s0 in self.hist:
            if tick - 90 <= t0 <= tick - 15:
                r = (share - s0) / float(tick - t0)
                if r > 0:
                    dl = min(dl, tick + 0.8 * (es - share) / r)
                break
        nb = len(self.burning)
        N = nb / share if (share > 0.001 and nb > 0) else float(len(self.cells))
        need = int(math.ceil(es * N))
        vals = sorted(T.values())
        if 0 < need <= len(vals) and vals[need - 1] < INF:
            dl = min(dl, tick + vals[need - 1])
        return dl

    # ------------------------------------------------------------------ routes
    def _is_safe(self, c):
        return c[1] >= self.safe_from

    def _bfs(self, start, goal, avoid):
        if goal(start):
            return [start]
        prev = {start: None}
        q = deque([start])
        while q:
            c = q.popleft()
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n in prev or n not in self.cells:
                    continue
                if avoid and n in self.burning:
                    continue
                prev[n] = c
                if goal(n):
                    path = [n]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return path[::-1]
                q.append(n)
        return None

    def _bfs_dist(self, start):
        d = {start: 0}
        q = deque([start])
        while q:
            c = q.popleft()
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n in d or n not in self.cells or n in self.burning:
                    continue
                d[n] = d[c] + 1
                q.append(n)
        return d

    def _least_fire(self, start, goal):
        dist = {start: 0}
        prev = {start: None}
        h = [(0, start)]
        while h:
            dcur, c = heapq.heappop(h)
            if dcur > dist[c]:
                continue
            if goal(c):
                path = [c]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                path = path[::-1]
                nf = sum(1 for p in path[1:] if p in self.burning)
                return path, nf
            for di, dj in DIRS:
                n = (c[0] + di, c[1] + dj)
                if n not in self.cells:
                    continue
                nd = dcur + 1 + (100 if n in self.burning else 0)
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(h, (nd, n))
        return None, 0

    def _slack(self, path, t0, T):
        if not path:
            return INF
        return min(T.get(c, INF) - (t0 + self.tpc * k) for k, c in enumerate(path))

    def _reach_fn(self, cell):
        i, j = cell
        return lambda c: max(abs(c[0] - i), abs(c[1] - j)) <= 1

    def _vpick(self, it, tg, T):
        v = float(it.get("value") or 0)
        start = float(it.get("start") or v)
        cell = tuple(it["cell"])
        Ti = 0.0 if it.get("burning") else T.get(cell, INF)
        loss = self.item_loss * start * max(0.0, tg - Ti)
        return max(0.0, v - loss)

    # ------------------------------------------------------------------ bag carried
    def _with_bag(self, obs, tick, T, dl, robot, items, total, home_ticks):
        if home_ticks is None:
            return ("home", True)
        if robot in self.burning:
            return ("home",)
        hp = self._bfs(robot, self._is_safe, True)
        if hp is None:
            return ("home", True)
        s_now = self._slack(hp, 0, T)
        bag_val = float(obs.get("bag_value") or 0)
        if s_now < 20 or tick + home_ticks > dl - 10 or len(obs.get("bag") or []) >= 4:
            return ("home",)
        need = 30.0 + 60.0 * bag_val / total
        best, bs = None, 0.0
        for it in items:
            tg = it.get("ticks_to_get")
            if tg is None or tg > 30 or (it.get("value") or 0) <= 0.05:
                continue
            if self.skip.get(it["id"], -1) > tick:
                continue
            p = self._bfs(robot, self._reach_fn(tuple(it["cell"])), True)
            if not p:
                continue
            reach = p[-1]
            h2 = self._bfs(reach, self._is_safe, True)
            if not h2:
                continue
            th2 = self.tpc * (len(h2) - 1) + self.drop_t
            tot = tg + th2
            if tick + tot > dl - 15:
                continue
            sl = min(self._slack(p, 0, T), T.get(reach, INF) - tg, self._slack(h2, tg, T))
            if sl < need:
                continue
            extra = tot - home_ticks
            sep = 2 * self.tpc * (len(h2) - 1) + self.pick_t + self.drop_t
            if extra >= sep:
                continue
            v = self._vpick(it, tg, T)
            if v <= 0.05:
                continue
            sc = v / max(extra, 1.0)
            if sc > bs:
                best, bs = it, sc
        if best is not None:
            return ("get", best["id"])
        return ("home",)

    # ------------------------------------------------------------------ empty bag
    def _empty(self, obs, tick, T, dl, robot, items, total, health):
        if robot in self.burning:
            return self._escape(robot, T)

        for n_out, n_reach, n_home in ((10.0, 5.0, 20.0), (0.0, 0.0, 5.0)):
            best, bs = None, 0.0
            for it in items:
                tg = it.get("ticks_to_get")
                if tg is None or (it.get("value") or 0) <= 0.05:
                    continue
                if self.skip.get(it["id"], -1) > tick:
                    continue
                cell = tuple(it["cell"])
                p = self._bfs(robot, self._reach_fn(cell), True)
                if not p:
                    continue
                reach = p[-1]
                h2 = self._bfs(reach, self._is_safe, True)
                if not h2:
                    continue
                th2 = self.tpc * (len(h2) - 1) + self.drop_t
                tot = tg + th2
                if tick + tot > dl - 10:
                    continue
                if self._slack(p, 0, T) < n_out:
                    continue
                if T.get(reach, INF) - tg < n_reach:
                    continue
                if self._slack(h2, tg, T) < n_home:
                    continue
                v = self._vpick(it, tg, T)
                if v <= 0.05:
                    continue
                Ti = 0.0 if it.get("burning") else T.get(cell, INF)
                urg = 1.0 + max(0.0, 150.0 - Ti) / 150.0
                sc = v * urg / max(tot, 1.0)
                if sc > bs:
                    best, bs = it, sc
            if best is not None:
                return ("get", best["id"])

        # limited fire crossing for a valuable item
        if health >= 70:
            best, bs = None, 0.0
            for it in items:
                v = float(it.get("value") or 0)
                if v < 0.12 * total or v < 0.5:
                    continue
                if self.skip.get(it["id"], -1) > tick:
                    continue
                p, nf = self._least_fire(robot, self._reach_fn(tuple(it["cell"])))
                if p is None or nf == 0 or nf > 2:
                    continue
                reach = p[-1]
                hcost = self.tpc * self.hloss * nf + (self.pick_t * self.hloss if reach in self.burning else 0)
                if health - hcost < 45:
                    continue
                h2 = self._bfs(reach, self._is_safe, True)
                if not h2:
                    continue
                tg = self.tpc * (len(p) - 1) + self.pick_t
                tot = tg + self.tpc * (len(h2) - 1) + self.drop_t
                if tick + tot > dl - 20:
                    continue
                if self._slack(h2, tg, T) < 30:
                    continue
                vp = self._vpick(it, tg, T)
                if vp <= 0.5:
                    continue
                sc = vp / tot
                if sc > bs:
                    best, bs = it, sc
            if best is not None:
                return ("get", best["id"], True)

        return self._park(robot, T, items)

    def _escape(self, robot, T):
        def goal(c):
            return c not in self.burning and T.get(c, INF) >= 15
        p, _ = self._least_fire(robot, goal)
        if p is None or len(p) < 2:
            p, _ = self._least_fire(robot, lambda c: c not in self.burning)
        if p is None or len(p) < 2:
            return ("wait", 1)
        return ("go", p[-1], True)

    def _park(self, robot, T, items):
        anything = any((it.get("value") or 0) > 0.05 for it in items)
        inside = robot[1] >= self.safe_from
        Tr = T.get(robot, INF)
        if not inside or Tr < 40:
            d = self._bfs_dist(robot)
            best, bsc = None, -INF
            for c, k in d.items():
                if c[1] < self.safe_from:
                    continue
                sc = min(T.get(c, INF), 400.0) - 2.0 * k
                if sc > bsc:
                    best, bsc = c, sc
            if best is not None and best != robot:
                if not inside or min(T.get(best, INF), 400.0) > min(Tr, 400.0) + 20:
                    return ("go", best)
            if best is None and not inside and Tr < 30:
                p, _ = self._least_fire(robot, self._is_safe)
                if p is not None and len(p) >= 2:
                    return ("go", p[-1], True)
        if anything:
            return ("wait", 10)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_more/wind/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.7129,
   "score": 0.6452,
   "ticks": 274,
   "health": 100.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00079,
   "slowest_decision": 0.00168,
   "commands": [
    "get 5",
    "get 3",
    "home",
    "get 7",
    "home",
    "get 0",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "111": {
   "reflex": 0.4,
   "score": 0.55,
   "ticks": 248,
   "health": 100.0,
   "died": false,
   "decisions": 20,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00117,
   "slowest_decision": 0.00259,
   "commands": [
    "get 6",
    "home",
    "get 2",
    "get 7",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 0.9286,
   "ticks": 304,
   "health": 100.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00102,
   "slowest_decision": 0.0016,
   "commands": [
    "get 3",
    "get 6",
    "get 2",
    "home",
    "get 4",
    "home",
    "get 7",
    "home",
    "get 1",
    "get 5",
    "home"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.4054,
   "ticks": 263,
   "health": 100.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00188,
   "slowest_decision": 0.00382,
   "commands": [
    "get 3",
    "get 5",
    "home",
    "get 6",
    "home",
    "go (15, 12)",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "114": {
   "reflex": 0.2963,
   "score": 0.1481,
   "ticks": 147,
   "health": 100.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00145,
   "slowest_decision": 0.00178,
   "commands": [
    "get 0",
    "home",
    "get 1",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "115": {
   "reflex": 0.2581,
   "score": 0.0,
   "ticks": 171,
   "health": 100.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00157,
   "slowest_decision": 0.00372,
   "commands": [
    "go (0, 14)",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.5833,
   "ticks": 220,
   "health": 100.0,
   "died": false,
   "decisions": 19,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00178,
   "slowest_decision": 0.0026,
   "commands": [
    "get 3",
    "get 1",
    "get 4",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "117": {
   "reflex": 0.9167,
   "score": 0.9167,
   "ticks": 372,
   "health": 100.0,
   "died": false,
   "decisions": 26,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00109,
   "slowest_decision": 0.00162,
   "commands": [
    "get 6",
    "get 4",
    "get 1",
    "get 5",
    "home",
    "get 0",
    "get 7",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10"
   ]
  },
  "118": {
   "reflex": 0.66,
   "score": 0.3182,
   "ticks": 334,
   "health": 100.0,
   "died": false,
   "decisions": 29,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.001,
   "slowest_decision": 0.00178,
   "commands": [
    "get 5",
    "get 0",
    "home",
    "get 1",
    "get 4",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "119": {
   "reflex": 0.6429,
   "score": 0.1071,
   "ticks": 254,
   "health": 100.0,
   "died": false,
   "decisions": 23,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00222,
   "slowest_decision": 0.00359,
   "commands": [
    "get 7",
    "home",
    "get 2",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (15, 11)",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.4603,
 "deaths": 0,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.0014,
 "slowest_decision": 0.00382,
 "reflex_mean": 0.6159,
 "gap_to_reflex": -0.1557,
 "gap_interval": [
  -0.2691,
  -0.0421
 ],
 "ahead_level_behind": [
  1,
  2,
  7
 ]
}

# The task

The program will play the wind task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.