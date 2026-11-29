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

## Room 100: final score 0.567, ended at tick 362 with health 100; 7 decisions

Decision 1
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
Chose: get item 5 (worth 8.0 now; about 42 ticks), after 3.6 s of thinking (37 ticks standing)
Result: ok, 40 ticks

Decision 2
Time: tick 77; at most 423 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 4 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks), after 2.3 s of thinking (24 ticks standing)
Result: ok, 14 ticks

Decision 3
Time: tick 115; at most 385 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 14 ticks), after 2.1 s of thinking (22 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 151; at most 349 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.0; about 45 ticks), after 1.6 s of thinking (17 ticks standing)
Result: ok, 45 ticks

Decision 5
Time: tick 213; at most 287 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 48 ticks; 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 18 ticks), after 3.5 s of thinking (36 ticks standing)
Result: ok, 18 ticks

Decision 6
Time: tick 267; at most 233 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 15.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 13 ticks), after 3.4 s of thinking (34 ticks standing)
Result: ok, 13 ticks

Decision 7
Time: tick 314; at most 186 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 17.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 42 ticks), after 2.5 s of thinking (26 ticks standing)
Result: episode over, 22 ticks

## Room 101: final score 0.562, ended at tick 308 with health 100; 5 decisions

Decision 1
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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.3 s of thinking (13 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 33; at most 467 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 2.2 s of thinking (23 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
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
Chose: get item 6 (worth 2.0 now; about 10 ticks), after 4.8 s of thinking (49 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 145; at most 355 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 18.0; about 21 ticks), after 5.0 s of thinking (50 ticks standing)
Result: ok, 21 ticks

Decision 5
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 18.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (2, 4): worth 2.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 24 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 62 ticks), after 2.9 s of thinking (30 ticks standing)
Result: ok, 62 ticks

## Room 102: final score 0.000, ended at tick 194 with health 0; 3 decisions

Decision 1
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
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 3.7 s of thinking (38 ticks standing)
Result: ok, 10 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 2.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 27 ticks; 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 30 ticks), after 6.1 s of thinking (61 ticks standing)
Result: ok, 28 ticks

Decision 3
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 1.8 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 44 ticks; 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 18 ticks), after 7.1 s of thinking (72 ticks standing)
Result: (the episode ended first)

## Room 103: final score 0.000, ended at tick 229 with health 0; 3 decisions

Decision 1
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
Chose: get item 0 (worth 8.0 now; about 30 ticks), after 4.1 s of thinking (41 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 69; at most 431 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (8, 3), health 32 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 53 ticks), after 7.3 s of thinking (73 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (8, 3), health 32 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 7.9 s of thinking (80 ticks standing)
Result: episode over, 7 ticks

## Room 104: final score 0.636, ended at tick 328 with health 100; 7 decisions

Decision 1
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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.7 s of thinking (18 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Chose: get item 7 (worth 5.0 now; about 18 ticks), after 2.6 s of thinking (26 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 2.8 s of thinking (29 ticks standing)
Result: ok, 18 ticks

Decision 4
Time: tick 129; at most 371 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 26 ticks), after 3.9 s of thinking (39 ticks standing)
Result: ok, 26 ticks

Decision 5
Time: tick 194; at most 306 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 1.8 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 18 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 21.0; about 17 ticks), after 3.0 s of thinking (30 ticks standing)
Result: ok, 17 ticks

Decision 6
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 14 ticks), after 4.6 s of thinking (47 ticks standing)
Result: ok, 14 ticks

Decision 7
Time: tick 302; at most 198 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 21.0 of 33.0.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 5 ticks), after 3.2 s of thinking (32 ticks standing)
Result: (the episode ended first)

## Room 105: final score 0.558, ended at tick 259 with health 0; 5 decisions

Decision 1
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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 1.3 s of thinking (14 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 1.9 s of thinking (19 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 77; at most 423 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 1 (worth 8.0 now; about 22 ticks), after 4.3 s of thinking (44 ticks standing)
Result: ok, 22 ticks

Decision 4
Time: tick 143; at most 357 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 24.0; no fire-free route, time unknown), after 4.5 s of thinking (45 ticks standing)
Result: ok, 45 ticks

Decision 5
Time: tick 233; at most 267 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (8, 11), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 43.0.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 6.2 s of thinking (62 ticks standing)
Result: (the episode ended first)

## Room 106: final score 0.381, ended at tick 266 with health 4; 5 decisions

Decision 1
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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 1.6 s of thinking (17 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 45; at most 455 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Chose: get item 3 (worth 5.0 now; about 78 ticks), after 4.4 s of thinking (45 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 90; at most 410 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 3.5 s of thinking (36 ticks standing)
Result: ok, 21 ticks

Decision 4
Time: tick 147; at most 353 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 43 ticks; 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (9, 9): worth 0.1 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 4 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 3.2 s of thinking (33 ticks standing)
Result: ok, 78 ticks

Decision 5
Time: tick 258; at most 242 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (12, 3), health 4 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5 (worth 1.0 now; about 18 ticks), after 5.5 s of thinking (55 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.737, ended at tick 402 with health 12; 7 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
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
Chose: get item 5 (worth 8.0 now; about 46 ticks), after 3.7 s of thinking (37 ticks standing)
Result: ok, 44 ticks

Decision 2
Time: tick 81; at most 419 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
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
Chose: get item 4 (worth 5.0 now; about 38 ticks), after 2.7 s of thinking (27 ticks standing)
Result: ok, 38 ticks

Decision 3
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 14 ticks), after 4.3 s of thinking (43 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 203; at most 297 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 14.0; about 53 ticks), after 2.0 s of thinking (20 ticks standing)
Result: ok, 53 ticks

Decision 5
Time: tick 276; at most 224 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 26 ticks), after 2.7 s of thinking (28 ticks standing)
Result: ok, 30 ticks

Decision 6
Time: tick 334; at most 166 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (9, 7), health 50 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 14.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 14 ticks), after 3.7 s of thinking (37 ticks standing)
Result: ok, 14 ticks

Decision 7
Time: tick 385; at most 115 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (10, 7), health 46 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 14.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 46 ticks; no fire-free route to it
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 25 ticks), after 3.8 s of thinking (38 ticks standing)
Result: (the episode ended first)

## Room 108: final score 0.849, ended at tick 500 with health 18; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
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
Chose: get item 7 (worth 8.0 now; about 18 ticks), after 1.7 s of thinking (17 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 37; at most 463 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks), after 4.0 s of thinking (41 ticks standing)
Result: ok, 22 ticks

Decision 3
Time: tick 100; at most 400 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 10 ticks), after 2.8 s of thinking (29 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 42 ticks), after 4.3 s of thinking (43 ticks standing)
Result: ok, 42 ticks

Decision 5
Time: tick 224; at most 276 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 20.0; about 17 ticks), after 2.0 s of thinking (21 ticks standing)
Result: ok, 17 ticks

Decision 6
Time: tick 262; at most 238 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 33.0.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 54 ticks), after 2.6 s of thinking (27 ticks standing)
Result: no route, 16 ticks

Decision 7
Time: tick 305; at most 195 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (8, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 33.0.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 3.7 s of thinking (37 ticks standing)
Result: ok, 38 ticks

Decision 8
Time: tick 380; at most 120 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (10, 3), health 66 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 20.0 of 33.0.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 3.9 s of thinking (40 ticks standing)
Result: ok, 45 ticks

Decision 9
Time: tick 465; at most 35 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (8, 11), health 18 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 30 ticks), after 6.3 s of thinking (64 ticks standing)
Result: (the episode ended first)

## Room 109: final score 0.000, ended at tick 118 with health 0; 3 decisions

Decision 1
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
Chose: get item 7 (worth 8.0 now; about 54 ticks), after 3.5 s of thinking (36 ticks standing)
Result: no route, 0 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 50 ticks), after 3.8 s of thinking (38 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (9, 7), health 88 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 5.1 s of thinking (52 ticks standing)
Result: (the episode ended first)

# The previous round's program

```python
"""Fire-task program: greedy value-per-tick fetching with explicit fire-front and episode-end safety checks."""

import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.cross_skip = set()  # fire-crossing gets that failed
        self.zero_fails = 0
        self.hist = []
        self.fire0 = None
        self.t0 = None
        self.d0 = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _bfs8(sources, walls, nx, ny):
        d = {}
        q = deque()
        for s in sources:
            if s not in d:
                d[s] = 0
                q.append(s)
        while q:
            c = q.popleft()
            dc = d[c] + 1
            for di, dj in N8:
                n = (c[0] + di, c[1] + dj)
                if n in d or n in walls or not (0 <= n[0] < nx and 0 <= n[1] < ny):
                    continue
                d[n] = dc
                q.append(n)
        return d

    @staticmethod
    def _dij(starts, open_, burning, reverse):
        """Lexicographic (burning cells crossed, steps). reverse=True: distances TO the starts."""
        best, par, order = {}, {}, []
        h = []
        cnt = 0
        for s in starts:
            heapq.heappush(h, (0, 0, cnt, s, None))
            cnt += 1
        while h:
            b, st, _, c, p = heapq.heappop(h)
            if c in best:
                continue
            best[c] = (b, st)
            par[c] = p
            order.append(c)
            for di, dj in N4:
                n = (c[0] + di, c[1] + dj)
                if n in best or n not in open_:
                    continue
                if reverse:
                    add = 1 if c in burning else 0
                else:
                    add = 1 if n in burning else 0
                cnt += 1
                heapq.heappush(h, (b + add, st + 1, cnt, n, c))
        return best, par, order

    # ------------------------------------------------------------------ entry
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

    def _decide(self, obs):
        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        iloss = costs.get("item_loss_per_tick", 0.02)
        hloss = costs.get("health_loss_per_tick", 2.0)

        # ---- failures of the last command
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if not res.get("done"):
                if last[0] == "get" and len(last) > 1:
                    if any(x is True for x in last[2:]):
                        self.cross_skip.add(last[1])
                    else:
                        self.skip.add(last[1])
                if (res.get("ticks") or 0) == 0:
                    self.zero_fails += 1
                else:
                    self.zero_fails = 0
            else:
                self.zero_fails = 0
        if self.zero_fails >= 4:
            self.zero_fails = 0
            return ("wait", 5)

        tick = obs.get("tick", 0)
        ticks_left = obs.get("ticks_left", 500 - tick)
        g = obs["grid"]
        nx, ny = g["nx"], g["ny"]
        safe_from = g.get("safe_rows_from", 11)
        walls = set(tuple(c) for c in g.get("walls", []))
        open_ = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        robot = obs["robot"]
        r = tuple(robot["cell"])
        open_.add(r)
        health = obs.get("health", 100)
        in_fire = bool(robot.get("in_fire")) or r in burning
        in_safe = bool(robot.get("in_safe")) or r[1] >= safe_from
        bag = obs.get("bag") or []
        bv = obs.get("bag_value") or 0.0
        total = obs.get("total_value") or self.rules.get("total_value") or 1.0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", 0.5) or 0.5

        # ---- fire spread speed (ticks per cell), measured
        if burning and self.fire0 is None:
            self.fire0 = set(burning)
            self.t0 = tick
            self.d0 = self._bfs8(self.fire0, walls, nx, ny)
        T = 10.0
        if self.fire0 is not None:
            R = 0
            for c in burning:
                dc = self.d0.get(c)
                if dc is not None and dc > R:
                    R = dc
            el = tick - self.t0
            if R >= 1 and el > 0:
                T = max(5.0, min(25.0, el / (R + 0.5)))
        Te = 0.85 * T
        fd = self._bfs8(burning, walls, nx, ny) if burning else {}

        # ---- when will the episode end
        self.hist.append((tick, share))
        t_end = float(ticks_left)
        ref = None
        for (t, s) in self.hist:
            if t >= tick - 80 and tick - t >= 15:
                ref = (t, s)
                break
        if ref is not None:
            rate = (share - ref[1]) / max(1, tick - ref[0])
            if rate > 0:
                t_end = min(t_end, (end_share - share) / rate / 1.3)

        # ---- alarm (version 2)
        door_limit = INF
        door_row = 5
        al = obs.get("alarm")
        if al:
            dc = al.get("door_cells")
            if dc:
                try:
                    door_row = int(dc[0][1])
                except Exception:
                    pass
            if al.get("door_open", True) and not al.get("passed"):
                if al.get("on") and al.get("ticks_to_deadline") is not None:
                    lim = al["ticks_to_deadline"]
                else:
                    lim = max((al.get("earliest") or 0) - tick, al.get("warning") or 0)
                if al.get("effect") == "end":
                    t_end = min(t_end, lim)
                else:
                    door_limit = lim

        # ---- routes
        RB, _, _ = self._dij([r], open_, burning, False)
        safe_cells = [c for c in open_ if c[1] >= safe_from]
        HB, HP, horder = self._dij(safe_cells, open_, burning, True)
        m = {}
        for c in horder:
            b, st = HB[c]
            if b > 0:
                continue
            p = HP[c]
            fdt = fd.get(c, INF) * Te
            if p is None:
                m[c] = 0.0 if c in burning else INF
            else:
                mp = m.get(p)
                if mp is None:
                    continue
                m[c] = min(fdt, mp - tpc)

        people = obs.get("people")
        carrying_person = bool(people and people.get("with_robot"))
        p_slow = (people.get("slow") or 1.0) if people else 1.0
        home_obs = obs.get("home") or {}
        home_ff = home_obs.get("ticks") is not None

        items = obs.get("items") or []

        def reach_cells(cell):
            out = []
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    c = (cell[0] + di, cell[1] + dj)
                    if c in open_ and c in RB:
                        out.append(c)
            return out

        def best_fire_free(margin, with_bag):
            best, bscore = None, 0.0
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it["id"]
                v = it.get("value") or 0.0
                start = it.get("start") or v
                if v <= 0 or k in self.skip:
                    continue
                person = it.get("kind") == "person"
                if person and with_bag:
                    continue
                t_get = it.get("ticks_to_get")
                if t_get is None:
                    continue
                cell = tuple(it["cell"])
                rc = [c for c in reach_cells(cell) if RB[c][0] == 0]
                if rc:
                    c = min(rc, key=lambda x: (RB[x][1], HB.get(x, (9, 999))[1]))
                elif cell in open_:
                    c = cell
                else:
                    continue
                if c not in HB or HB[c][0] > 0:
                    continue
                hf = p_slow if person else 1.0
                th = hf * tpc * HB[c][1] + drop_t
                if t_get + th + 8 > t_end:
                    continue
                if m.get(c, -INF) - t_get < margin:
                    continue
                if cell[1] < door_row and door_limit < INF:
                    if t_get + hf * tpc * max(0, door_row + 1 - c[1]) + 6 > door_limit:
                        continue
                fdi = fd.get(cell, INF)
                if it.get("burning"):
                    v_arr = v - iloss * start * t_get
                else:
                    v_arr = v - iloss * start * max(0.0, t_get - fdi * Te)
                if v_arr <= 0.02 * start:
                    continue
                score = v_arr / (t_get + 0.5 * th + 5)
                if not it.get("burning") and fdi * Te < 60:
                    score *= 1.3
                if score > bscore:
                    best, bscore = k, score
            return best

        def best_crossing():
            best, bscore = None, 0.0
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it["id"]
                v = it.get("value") or 0.0
                start = it.get("start") or v
                if v <= 0 or k in self.cross_skip:
                    continue
                cell = tuple(it["cell"])
                rc = [c for c in reach_cells(cell) if c in HB]
                if not rc:
                    continue
                c = min(rc, key=lambda x: (RB[x][0] + HB[x][0], RB[x][1] + HB[x][1]))
                bg, bb = RB[c][0], HB[c][0]
                nb = bg + bb
                if nb > 4:
                    continue
                need_h = hloss * tpc * (nb + 2)
                if health - need_h < 30:
                    continue
                hf = p_slow if it.get("kind") == "person" else 1.0
                t = tpc * RB[c][1] + pick_t + hf * tpc * HB[c][1] + drop_t
                if t + 10 > t_end:
                    continue
                t_go = tpc * RB[c][1] + pick_t
                if it.get("burning"):
                    v_arr = v - iloss * start * t_go
                else:
                    v_arr = v - iloss * start * max(0.0, t_go - fd.get(cell, INF) * Te)
                if v_arr < max(1.0, 0.04 * total):
                    continue
                score = v_arr / (t + 5) / (1.0 + 0.5 * nb)
                if score > bscore:
                    best, bscore = k, score
            return best

        # ---------------------------------------------------------- with a bag
        if bag:
            if in_safe:
                return ("drop",)
            if not home_ff:
                return ("home", True)
            if carrying_person or in_fire:
                return ("home",)
            need = 12 + 60.0 * bv / total
            if m.get(r, -INF) < need:
                return ("home",)
            if home_obs["ticks"] + 10 > t_end:
                return ("home",)
            if r[1] < door_row and door_limit < INF:
                if door_limit - (tpc * (door_row + 1 - r[1]) + 8) < 20:
                    return ("home",)
            k = best_fire_free(need, True)
            if k is None:
                return ("home",)
            return ("get", k)

        # ---------------------------------------------------------- empty bag
        if in_fire:
            cands = [c for c in RB if c not in burning and c != r]
            if cands:
                tgt = min(cands, key=lambda c: (RB[c][0], RB[c][1], -c[1]))
                return ("go", tgt, True)
        k = best_fire_free(0.0, False)
        if k is not None:
            return ("get", k)
        k = best_crossing()
        if k is not None:
            return ("get", k, True)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_more/fire/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.6452,
   "ticks": 212,
   "health": 100.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00125,
   "slowest_decision": 0.00156,
   "commands": [
    "get 3",
    "get 7",
    "get 0",
    "home",
    "get 5 True",
    "home"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 195,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00119,
   "slowest_decision": 0.00151,
   "commands": [
    "get 6",
    "home",
    "get 7",
    "get 2",
    "home",
    "get 0",
    "home"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 0.9286,
   "ticks": 286,
   "health": 100.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00122,
   "slowest_decision": 0.00155,
   "commands": [
    "get 3",
    "get 6",
    "get 4",
    "get 2",
    "get 5",
    "get 1",
    "home",
    "get 7",
    "home"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.5222,
   "ticks": 209,
   "health": 20.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00124,
   "slowest_decision": 0.00154,
   "commands": [
    "get 3",
    "get 5",
    "home",
    "get 6",
    "home",
    "get 2 True",
    "home True",
    "go (8, 12) True"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.6296,
   "ticks": 215,
   "health": 36.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00123,
   "slowest_decision": 0.00152,
   "commands": [
    "get 6",
    "get 0",
    "get 4",
    "home",
    "get 1",
    "drop",
    "get 7 True",
    "home True"
   ]
  },
  "115": {
   "reflex": 0.5161,
   "score": 0.5806,
   "ticks": 245,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00123,
   "slowest_decision": 0.00158,
   "commands": [
    "get 0 True",
    "home",
    "get 7",
    "home",
    "get 4 True",
    "home [no route]",
    "home True",
    "go (3, 11) True [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.8056,
   "ticks": 283,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00123,
   "slowest_decision": 0.00156,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "home",
    "get 6 True",
    "home",
    "get 5 True",
    "home"
   ]
  },
  "117": {
   "reflex": 0.8333,
   "score": 0.89,
   "ticks": 323,
   "health": 62.0,
   "died": false,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.0012,
   "slowest_decision": 0.0015,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "get 0",
    "get 5",
    "home",
    "get 7 True",
    "home",
    "get 2 True",
    "home True"
   ]
  },
  "118": {
   "reflex": 0.6818,
   "score": 0.4545,
   "ticks": 224,
   "health": 70.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00123,
   "slowest_decision": 0.0016,
   "commands": [
    "get 5",
    "get 0",
    "get 1",
    "get 4",
    "home",
    "get 7 True",
    "home True"
   ]
  },
  "119": {
   "reflex": 0.2857,
   "score": 0.3929,
   "ticks": 151,
   "health": 46.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00124,
   "slowest_decision": 0.00152,
   "commands": [
    "get 7",
    "home",
    "get 2",
    "home",
    "get 0 True",
    "home True",
    "go (8, 12) True"
   ]
  }
 },
 "n": 10,
 "mean": 0.6499,
 "deaths": 1,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00123,
 "slowest_decision": 0.0016,
 "reflex_mean": 0.6255,
 "gap_to_reflex": 0.0244,
 "gap_interval": [
  -0.0506,
  0.0957
 ],
 "ahead_level_behind": [
  5,
  3,
  2
 ]
}

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.