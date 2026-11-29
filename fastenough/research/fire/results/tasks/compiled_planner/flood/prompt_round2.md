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
Flood: water spreads from a leak at (9, 10); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.

Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank

What you did so far:
  nothing yet

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item, ~ water):
14 ==##############
13 ==#####=========
12 ================
11 ================
10 .........~......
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

## Room 100: final score 0.700, ended at tick 500 with health 100; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 14 ticks) (expected final score 0.673; letting the simple rule finish from here: 0.634)
Result: ok, 12 ticks

Decision 2
Time: tick 12; at most 488 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 38 ticks) (expected final score 0.677; letting the simple rule finish from here: 0.600)
Result: ok, 38 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 10 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 5.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 31 ticks; 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 10 ticks) (expected final score 0.704; letting the simple rule finish from here: 0.702)
Result: ok, 10 ticks

Decision 4
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 12 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 3.4 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 21 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 47 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 5
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 19 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 1.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 7 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 51 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 58 ticks) (expected final score 0.701; letting the simple rule finish from here: 0.700)
Result: ok, 80 ticks

Decision 6
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 67 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (6, 1): worth 1.0 (started at 1); 10 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: ok, 10 ticks

Decision 7
Time: tick 164; at most 336 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 73 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (6, 1): worth 1.0 (started at 1); 10 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 74 ticks) (expected final score 0.701; letting the simple rule finish from here: 0.700)
Result: ok, 173 ticks

Decision 8
Time: tick 337; at most 163 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (6, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 155 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 85 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 21.0; about 85 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: ok, 155 ticks

Decision 9
Time: tick 492; at most 8 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 163 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: episode over, 8 ticks

## Room 101: final score 0.969, ended at tick 332 with health 0; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 7 (worth 5.0 now; about 50 ticks) (expected final score 0.940; letting the simple rule finish from here: 0.812)
Result: ok, 48 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 3 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 46 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.967)
Result: ok, 46 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 11 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 22 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 22 ticks

Decision 4
Time: tick 116; at most 384 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 16 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 42 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 42 ticks

Decision 5
Time: tick 158; at most 342 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 25 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 10 ticks

Decision 6
Time: tick 168; at most 332 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 26 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 10 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 10 ticks

Decision 7
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 26 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 70 ticks

Decision 8
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (14, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 31.0; about 13 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 13 ticks

Decision 9
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: episode over, 71 ticks

## Room 102: final score 0.526, ended at tick 500 with health 100; 29 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.325; letting the simple rule finish from here: 0.325)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 38 ticks) (expected final score 0.530; letting the simple rule finish from here: 0.291)
Result: ok, 40 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (6, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.5, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 16 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 12 cells away, about 74 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 57 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 26 ticks) (expected final score 0.466; letting the simple rule finish from here: 0.419)
Result: ok, 26 ticks

Decision 4
Time: tick 76; at most 424 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.5, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 30 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 76 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (8, 6): worth 0.7 (started at 1), IN WATER: loses 0.01 per tick; 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 61 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.500; letting the simple rule finish from here: 0.500)
Result: ok, 10 ticks

Decision 5
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 14.5, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 36 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 76 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (8, 6): worth 0.6 (started at 1), IN WATER: loses 0.01 per tick; 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 63 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 76 ticks) (expected final score 0.544; letting the simple rule finish from here: 0.500)
Result: ok, 125 ticks

Decision 6
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.2, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 124 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.2; about 37 ticks) (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 65 ticks

Decision 7
Time: tick 276; at most 224 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 8
Time: tick 286; at most 214 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 9
Time: tick 296; at most 204 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 10
Time: tick 306; at most 194 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 11
Time: tick 316; at most 184 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 12
Time: tick 326; at most 174 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 13
Time: tick 336; at most 164 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 14
Time: tick 346; at most 154 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 15
Time: tick 356; at most 144 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 16
Time: tick 366; at most 134 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 17
Time: tick 376; at most 124 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 18
Time: tick 386; at most 114 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 19
Time: tick 396; at most 104 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 20
Time: tick 406; at most 94 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 21
Time: tick 416; at most 84 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 22
Time: tick 426; at most 74 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 23
Time: tick 436; at most 64 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 24
Time: tick 446; at most 54 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

Decision 25
Time: tick 456; at most 44 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.2 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 8 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.526; letting the simple rule finish from here: 0.526)
Result: ok, 10 ticks

(4 later decisions not shown)

## Room 103: final score 0.297, ended at tick 260 with health 84; 5 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 12 cells away, about 62 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.149; letting the simple rule finish from here: 0.122)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 14 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 6 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 11.0; about 45 ticks) (expected final score 0.223; letting the simple rule finish from here: 0.223)
Result: ok, 49 ticks

Decision 4
Time: tick 99; at most 401 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (4, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 10 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 19 cells away, about 86 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 17 cells away, about 92 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 19 cells away, about 86 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 86 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 8 ticks

Decision 5
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (4, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 13 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: episode over, 153 ticks

## Room 104: final score 0.729, ended at tick 500 with health 100; 20 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 7 (worth 5.0 now; about 22 ticks) (expected final score 0.599; letting the simple rule finish from here: 0.583)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 2.6 (started at 3), IN WATER: loses 0.03 per tick; 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 6 (worth 2.6 now; about 18 ticks) (expected final score 0.548; letting the simple rule finish from here: 0.533)
Result: ok, 18 ticks

Decision 3
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 7 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 14 ticks) (expected final score 0.623; letting the simple rule finish from here: 0.623)
Result: ok, 14 ticks

Decision 4
Time: tick 52; at most 448 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 8 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 3 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 25 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 38 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.629)
Result: ok, 38 ticks

Decision 5
Time: tick 90; at most 410 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 23 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 10 cells away, about 58 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 10 ticks) (expected final score 0.692; letting the simple rule finish from here: 0.692)
Result: ok, 10 ticks

Decision 6
Time: tick 100; at most 400 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 29 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 14 cells away, about 70 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 10 cells away, about 62 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 70 ticks) (expected final score 0.683; letting the simple rule finish from here: 0.670)
Result: ok, 87 ticks

Decision 7
Time: tick 187; at most 313 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 94 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 2 at (2, 9): worth 1.8 (started at 3), IN WATER: loses 0.03 per tick; 12 cells away, about 88 ticks to walk there and pick it
  item 3 at (14, 1): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 75 ticks to walk there and bank
Chose: get item 2 (worth 1.8 now; about 88 ticks) (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 144 ticks

Decision 8
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (3, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 135 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 29 ticks) (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 50 ticks

Decision 9
Time: tick 381; at most 119 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 10
Time: tick 391; at most 109 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 11
Time: tick 401; at most 99 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 12
Time: tick 411; at most 89 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 13
Time: tick 421; at most 79 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 14
Time: tick 431; at most 69 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 15
Time: tick 441; at most 59 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 16
Time: tick 451; at most 49 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 17
Time: tick 461; at most 39 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 18
Time: tick 471; at most 29 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 19
Time: tick 481; at most 19 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: ok, 10 ticks

Decision 20
Time: tick 491; at most 9 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 137 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.729; letting the simple rule finish from here: 0.729)
Result: episode over, 9 ticks

## Room 105: final score 0.930, ended at tick 401 with health 0; 8 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 2 (worth 8.0 now; about 26 ticks) (expected final score 0.477; letting the simple rule finish from here: 0.279)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 8 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 1 (worth 8.0 now; about 22 ticks) (expected final score 0.617; letting the simple rule finish from here: 0.529)
Result: ok, 22 ticks

Decision 3
Time: tick 46; at most 454 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 15 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 26 ticks) (expected final score 0.744; letting the simple rule finish from here: 0.600)
Result: ok, 26 ticks

Decision 4
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 25 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 50 ticks) (expected final score 0.372; letting the simple rule finish from here: 0.372)
Result: ok, 50 ticks

Decision 5
Time: tick 122; at most 378 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 32.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 35 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 32.0; about 17 ticks) (expected final score 0.744; letting the simple rule finish from here: 0.744)
Result: ok, 17 ticks

Decision 6
Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 40 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.744; letting the simple rule finish from here: 0.744)
Result: ok, 74 ticks

Decision 7
Time: tick 213; at most 287 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (1, 3), health 60 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 32.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 63 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected final score 0.791; letting the simple rule finish from here: 0.744)
Result: ok, 114 ticks

Decision 8
Time: tick 327; at most 173 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 11), health 20 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 40.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 92 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.930; letting the simple rule finish from here: 0.930)
Result: episode over, 74 ticks

## Room 106: final score 0.476, ended at tick 376 with health 0; 11 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.230)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 3 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 26 ticks) (expected final score 0.501; letting the simple rule finish from here: 0.381)
Result: ok, 28 ticks

Decision 3
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 6 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 26 ticks) (expected final score 0.536; letting the simple rule finish from here: 0.524)
Result: ok, 26 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (10, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 17 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 10.0; about 17 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 17 ticks

Decision 5
Time: tick 81; at most 419 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 22 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 66 ticks

Decision 6
Time: tick 147; at most 353 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (12, 3), health 60 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 50 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 3.0 now; about 50 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 50 ticks

Decision 7
Time: tick 197; at most 303 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (4, 1), health 60 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 61 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 5 at (11, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5 (worth 1.0 now; about 38 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 4 ticks

Decision 8
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (4, 0), health 60 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 61 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 34 ticks

Decision 9
Time: tick 235; at most 265 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (10, 0), health 26 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.0, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 72 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 6, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 38 ticks

Decision 10
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 0), health 16 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 10.0, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 79 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (1, 3): worth 0.6 (started at 1), IN WATER: loses 0.01 per tick; 3 cells away, about 28 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7 (worth 0.6 now; about 28 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 42 ticks

Decision 11
Time: tick 315; at most 185 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (2, 2), health 16 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 10.2, not banked yet. Banked so far: 10.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 87 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 10.2; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: episode over, 61 ticks

## Room 107: final score 0.738, ended at tick 500 with health 100; 12 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 8 cells away, about 44 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 22 ticks) (expected final score 0.598; letting the simple rule finish from here: 0.537)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 5 cells away, about 32 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 6 cells away, about 38 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 8 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.612; letting the simple rule finish from here: 0.612)
Result: ok, 10 ticks

Decision 3
Time: tick 30; at most 470 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 6 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 6 cells away, about 36 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 34 ticks) (expected final score 0.618; letting the simple rule finish from here: 0.481)
Result: ok, 34 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 13 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 54 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 53 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 46 ticks) (expected final score 0.687; letting the simple rule finish from here: 0.592)
Result: ok, 55 ticks

Decision 5
Time: tick 119; at most 381 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (11, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 13.2, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 44 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 56 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 80 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.6 (started at 1), IN WATER: loses 0.01 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 83 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 30 ticks) (expected final score 0.726; letting the simple rule finish from here: 0.708)
Result: ok, 55 ticks

Decision 6
Time: tick 174; at most 326 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (14, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 83 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 12 cells away, about 92 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 14 cells away, about 120 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 16 cells away, about 127 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 120 ticks) (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 220 ticks

Decision 7
Time: tick 394; at most 106 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 168 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 11 cells away, about 98 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 10 cells away, about 90 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 14.0; about 37 ticks) (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 65 ticks

Decision 8
Time: tick 459; at most 41 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 15 cells away, about 130 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 14 cells away, about 122 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 10 ticks

Decision 9
Time: tick 469; at most 31 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 15 cells away, about 130 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 14 cells away, about 122 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 10 ticks

Decision 10
Time: tick 479; at most 21 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 15 cells away, about 130 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 14 cells away, about 122 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 10 ticks

Decision 11
Time: tick 489; at most 11 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 15 cells away, about 130 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 14 cells away, about 122 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: ok, 10 ticks

Decision 12
Time: tick 499; at most 1 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 15 cells away, about 130 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 14 cells away, about 122 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.738; letting the simple rule finish from here: 0.738)
Result: episode over, 1 ticks

## Room 108: final score 0.727, ended at tick 500 with health 100; 24 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 3 (worth 5.0 now; about 30 ticks) (expected final score 0.651; letting the simple rule finish from here: 0.575)
Result: ok, 32 ticks

Decision 2
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 17 cells away, about 78 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 14 ticks) (expected final score 0.668; letting the simple rule finish from here: 0.668)
Result: ok, 14 ticks

Decision 3
Time: tick 46; at most 454 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 8 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 49 ticks; 16 cells away, about 74 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 10 ticks) (expected final score 0.721; letting the simple rule finish from here: 0.721)
Result: ok, 10 ticks

Decision 4
Time: tick 56; at most 444 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 14 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 9): worth 4.7 (started at 5), IN WATER: loses 0.05 per tick; 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 3): worth 1.6 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 39 ticks; 16 cells away, about 74 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 66 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 54 ticks) (expected final score 0.727; letting the simple rule finish from here: 0.641)
Result: ok, 64 ticks

Decision 5
Time: tick 120; at most 380 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 55 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 9): worth 1.5 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 56 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 96 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 65 ticks to walk there and bank
Chose: get item 4 (worth 1.0 now; about 14 ticks) (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 14 ticks

Decision 6
Time: tick 134; at most 366 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 62 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 9): worth 0.8 (started at 5), IN WATER: loses 0.05 per tick; 9 cells away, about 60 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 14 cells away, about 100 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 69 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 100 ticks) (expected final score 0.731; letting the simple rule finish from here: 0.727)
Result: ok, 163 ticks

Decision 7
Time: tick 297; at most 203 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 173 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 21 ticks) (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 35 ticks

Decision 8
Time: tick 332; at most 168 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 183 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 9
Time: tick 342; at most 158 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 183 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 10
Time: tick 352; at most 148 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 183 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 11
Time: tick 362; at most 138 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 183 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 12
Time: tick 372; at most 128 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 184 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 13
Time: tick 382; at most 118 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 14
Time: tick 392; at most 108 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 15
Time: tick 402; at most 98 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 16
Time: tick 412; at most 88 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 17
Time: tick 422; at most 78 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 18
Time: tick 432; at most 68 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 19
Time: tick 442; at most 58 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 20
Time: tick 452; at most 48 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 21
Time: tick 462; at most 38 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 22
Time: tick 472; at most 28 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 23
Time: tick 482; at most 18 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: ok, 10 ticks

Decision 24
Time: tick 492; at most 8 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.727; letting the simple rule finish from here: 0.727)
Result: episode over, 8 ticks

## Room 109: final score 0.539, ended at tick 306 with health 14; 8 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Chose: get item 4 (worth 3.0 now; about 22 ticks) (expected final score 0.500; letting the simple rule finish from here: 0.179)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 3 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 54 ticks) (expected final score 0.536; letting the simple rule finish from here: 0.348)
Result: no route, 12 ticks

Decision 3
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.554; letting the simple rule finish from here: 0.000)
Result: ok, 50 ticks

Decision 4
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (1, 9), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 11 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3 (worth 2.0 now; about 46 ticks) (expected final score 0.606; letting the simple rule finish from here: 0.578)
Result: ok, 54 ticks

Decision 5
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 10), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.1, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 20 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 54 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.469)
Result: ok, 54 ticks

Decision 6
Time: tick 190; at most 310 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (2, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 10.1, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 14 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 14 ticks

Decision 7
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (1, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.1, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 31 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.1; about 17 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 17 ticks

Decision 8
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (1, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.1 of 28.0.
Flood: water spreads from a leak at (15, 6); 38 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: episode over, 85 ticks

# The previous round's program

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

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/flood/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.8065,
   "ticks": 316,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 5e-05,
   "commands": [
    "get 5",
    "get 4",
    "get 3",
    "get 7",
    "get 0",
    "home",
    "get 2 True",
    "home True [episode over]"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.55,
   "ticks": 438,
   "health": 4.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "get 0 [no route]",
    "home",
    "get 1 True",
    "home True",
    "wait 20",
    "wait 20"
   ]
  },
  "112": {
   "reflex": 0.5514,
   "score": 0.7721,
   "ticks": 351,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 3",
    "get 4",
    "get 7",
    "get 0",
    "get 6",
    "get 2",
    "home"
   ]
  },
  "113": {
   "reflex": 0.4324,
   "score": 0.8108,
   "ticks": 417,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "get 1",
    "get 0",
    "get 4",
    "home"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.8378,
   "ticks": 273,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 6",
    "get 7",
    "get 3",
    "get 2",
    "get 4",
    "get 5",
    "get 0",
    "home"
   ]
  },
  "115": {
   "reflex": 0.2581,
   "score": 0.6452,
   "ticks": 187,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 3e-05,
   "commands": [
    "get 0",
    "get 6",
    "get 1",
    "get 2",
    "get 5",
    "get 7",
    "home"
   ]
  },
  "116": {
   "reflex": 0.5833,
   "score": 0.7817,
   "ticks": 398,
   "health": 60.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 2e-05,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "get 6",
    "get 5",
    "get 7",
    "get 0",
    "home [no route]",
    "home True"
   ]
  },
  "117": {
   "reflex": 0.7279,
   "score": 0.9458,
   "ticks": 331,
   "health": 100.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 3e-05,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "get 0",
    "get 7",
    "get 3",
    "get 2",
    "get 5",
    "home"
   ]
  },
  "118": {
   "reflex": 0.5364,
   "score": 0.6064,
   "ticks": 342,
   "health": 0.0,
   "died": true,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 3,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 3e-05,
   "commands": [
    "get 6",
    "get 7",
    "get 3 [no route]",
    "get 0 [no route]",
    "home True",
    "get 0",
    "get 5",
    "home",
    "get 3 True",
    "home True [episode over]"
   ]
  },
  "119": {
   "reflex": 0.2857,
   "score": 0.6379,
   "ticks": 144,
   "health": 0.0,
   "died": true,
   "decisions": 234,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 0",
    "get 1",
    "get 6",
    "home True",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)",
    "go (7, 11)"
   ]
  }
 },
 "n": 10,
 "mean": 0.7394,
 "deaths": 3,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 3e-05,
 "slowest_decision": 5e-05,
 "reflex_mean": 0.5041,
 "gap_to_reflex": 0.2353,
 "gap_interval": [
  0.134,
  0.3264
 ],
 "ahead_level_behind": [
  9,
  0,
  1
 ]
}

# The task

The program will play the flood task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.