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

# Recorded games of the slow agent on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.533, ended at tick 500 with health 100; 10 decisions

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
Chose: get item 5 (worth 8.0 now; about 42 ticks), after 2.3 s of thinking (24 ticks standing)
Result: ok, 40 ticks

Decision 2
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 14 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 2.7 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 17 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 47 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks), after 2.4 s of thinking (24 ticks standing)
Result: ok, 14 ticks

Decision 3
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 34 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 70 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 48 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 66 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 12 cells away, about 67 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 14 ticks), after 2.0 s of thinking (21 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 55 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 66 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 1.9 (started at 2), IN WATER: loses 0.02 per tick; 6 cells away, about 44 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 62 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 12 cells away, about 67 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 14 ticks), after 2.9 s of thinking (30 ticks standing)
Result: ok, 14 ticks

Decision 5
Time: tick 181; at most 319 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 91 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 90 ticks to walk there and pick it
  item 4 at (7, 8): worth 1.0 (started at 2), IN WATER: loses 0.02 per tick; 7 cells away, about 52 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 84 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 79 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 79 ticks), after 4.4 s of thinking (45 ticks standing)
Result: ok, 157 ticks

Decision 6
Time: tick 383; at most 117 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 161 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (1, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (7, 8): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.5 s of thinking (15 ticks standing)
Result: ok, 10 ticks

Decision 7
Time: tick 408; at most 92 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 163 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (1, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (7, 8): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.2 s of thinking (12 ticks standing)
Result: ok, 10 ticks

Decision 8
Time: tick 430; at most 70 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 163 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (1, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (7, 8): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.2 s of thinking (12 ticks standing)
Result: ok, 10 ticks

Decision 9
Time: tick 452; at most 48 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 163 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (1, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (7, 8): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.3 s of thinking (13 ticks standing)
Result: ok, 10 ticks

Decision 10
Time: tick 475; at most 25 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 30.0.
Flood: water spreads from a leak at (9, 10); 163 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (1, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 4 at (7, 8): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.4 s of thinking (15 ticks standing)
Result: ok, 10 ticks

## Room 101: final score 0.656, ended at tick 357 with health 86; 7 decisions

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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.6 s of thinking (16 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 1.8 s of thinking (19 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 85; at most 415 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 11 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 21 ticks), after 3.1 s of thinking (31 ticks standing)
Result: ok, 21 ticks

Decision 4
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 22 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 4.3 (started at 5), IN WATER: loses 0.05 per tick; 18 cells away, about 92 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 62 ticks), after 3.1 s of thinking (31 ticks standing)
Result: ok, 62 ticks

Decision 5
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 16.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 5 ticks), after 3.2 s of thinking (32 ticks standing)
Result: ok, 5 ticks

Decision 6
Time: tick 267; at most 233 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 66 ticks), after 2.4 s of thinking (25 ticks standing)
Result: no route, 0 ticks

Decision 7
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 32.0.
Flood: water spreads from a leak at (3, 0); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6, walking through fire (worth 2.0 now; no fire-free route, time unknown), after 3.0 s of thinking (31 ticks standing)
Result: episode over, 34 ticks

## Room 102: final score 0.370, ended at tick 500 with health 64; 17 decisions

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
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 1.4 s of thinking (14 ticks standing)
Result: ok, 10 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 30 ticks), after 3.5 s of thinking (35 ticks standing)
Result: ok, 51 ticks

Decision 3
Time: tick 110; at most 390 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 57 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 72 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 0.4 (started at 1), IN WATER: loses 0.01 per tick; 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 59 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 14 ticks), after 3.8 s of thinking (39 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 163; at most 337 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 3), health 88 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.7, not banked yet. Banked so far: 0.0 of 29.0.
Flood: water spreads from a leak at (7, 8); 106 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 2.2 (started at 3), IN WATER: loses 0.03 per tick; no fire-free route to it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 10.7; no fire-free route, time unknown), after 0.6 s of thinking (6 ticks standing)
Result: ok, 122 ticks

Decision 5
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (7 ticks standing)
Result: ok, 10 ticks

Decision 6
Time: tick 308; at most 192 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 7
Time: tick 324; at most 176 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 8
Time: tick 340; at most 160 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 9
Time: tick 356; at most 144 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.9 s of thinking (10 ticks standing)
Result: ok, 10 ticks

Decision 10
Time: tick 376; at most 124 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 11
Time: tick 392; at most 108 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.2 s of thinking (13 ticks standing)
Result: ok, 10 ticks

Decision 12
Time: tick 415; at most 85 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 13
Time: tick 431; at most 69 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 14
Time: tick 447; at most 53 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 15
Time: tick 463; at most 37 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.8 s of thinking (8 ticks standing)
Result: ok, 10 ticks

Decision 16
Time: tick 481; at most 19 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: ok, 10 ticks

Decision 17
Time: tick 497; at most 3 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Flood: water spreads from a leak at (7, 8); 133 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.2 s of thinking (12 ticks standing)
Result: (the episode ended first)

## Room 103: final score 0.000, ended at tick 260 with health 52; 3 decisions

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
Chose: get item 0 (worth 8.0 now; about 30 ticks), after 3.0 s of thinking (31 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 59; at most 441 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (8, 3), health 52 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 4 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 46 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 6.8 s of thinking (69 ticks standing)
Result: ok, 27 ticks

Decision 3
Time: tick 155; at most 345 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (6, 3), health 52 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.7, not banked yet. Banked so far: 0.0 of 37.0.
Flood: water spreads from a leak at (3, 3); 33 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 48 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 60 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 48 ticks to walk there and pick it
  item 4 at (0, 4): worth 2.0 (started at 3), IN WATER: loses 0.03 per tick; 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 32 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 9.7; no fire-free route, time unknown), after 10.9 s of thinking (109 ticks standing)
Result: (the episode ended first)

## Room 104: final score 0.449, ended at tick 500 with health 96; 6 decisions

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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 2.0 s of thinking (20 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 40; at most 460 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 8 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 2.0 (started at 3), IN WATER: loses 0.03 per tick; 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 29 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 18 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 17 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 0.8 (started at 3), IN WATER: loses 0.03 per tick; 2 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 33 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks), after 4.0 s of thinking (40 ticks standing)
Result: ok, 98 ticks

Decision 4
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.8, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (7, 10); 113 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 12 cells away, about 88 ticks to walk there and pick it
  item 2 at (2, 9): worth 0.9 (started at 3), IN WATER: loses 0.03 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 0.9 (started at 2), IN WATER: loses 0.02 per tick; 2 cells away, about 26 ticks to walk there and pick it
  item 6 at (7, 9): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 29 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 14.8; about 29 ticks), after 1.4 s of thinking (15 ticks standing)
Result: ok, 50 ticks

Decision 5
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.8 of 33.0.
Flood: water spreads from a leak at (7, 10); 130 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 15 cells away, about 124 ticks to walk there and pick it
  item 2 at (2, 9): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 124 ticks), after 3.9 s of thinking (40 ticks standing)
Result: no route, 0 ticks

Decision 6
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.8 of 33.0.
Flood: water spreads from a leak at (7, 10); 135 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 0.0 (started at 3), IN WATER: loses 0.03 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0, walking through fire (worth 2.0 now; no fire-free route, time unknown), after 3.7 s of thinking (38 ticks standing)
Result: episode over, 141 ticks

## Room 105: final score 0.372, ended at tick 368 with health 0; 5 decisions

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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 1.1 s of thinking (12 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 26; at most 474 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 8 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 2.7 s of thinking (28 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 84; at most 416 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 33 ticks), after 5.5 s of thinking (55 ticks standing)
Result: no route, 0 ticks

Decision 4
Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 40 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 16.0; no fire-free route, time unknown), after 4.7 s of thinking (47 ticks standing)
Result: ok, 41 ticks

Decision 5
Time: tick 227; at most 273 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (10, 11), health 54 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 43.0.
Flood: water spreads from a leak at (3, 8); 67 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 5.0 s of thinking (50 ticks standing)
Result: episode over, 91 ticks

## Room 106: final score 0.381, ended at tick 280 with health 0; 4 decisions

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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 1.7 s of thinking (17 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 45; at most 455 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 10 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 2.8 s of thinking (28 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 5.0 s of thinking (51 ticks standing)
Result: ok, 78 ticks

Decision 4
Time: tick 223; at most 277 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (12, 3), health 12 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 21.0.
Flood: water spreads from a leak at (4, 6); 67 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5 (worth 1.0 now; about 18 ticks), after 10.3 s of thinking (103 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.000, ended at tick 500 with health 100; 4 decisions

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
Chose: get item 5 (worth 8.0 now; about 46 ticks), after 2.8 s of thinking (28 ticks standing)
Result: ok, 55 ticks

Decision 2
Time: tick 83; at most 417 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 28 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (8, 4): worth 0.9 (started at 1), IN WATER: loses 0.01 per tick; 3 cells away, about 28 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 62 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 46 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5), IN WATER: loses 0.05 per tick; 9 cells away, about 48 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.9 (started at 1), IN WATER: loses 0.01 per tick; 10 cells away, about 54 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 12 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 61 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 48 ticks), after 3.9 s of thinking (39 ticks standing)
Result: ok, 110 ticks

Decision 3
Time: tick 232; at most 268 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (11, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 112 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (8, 4): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.8 (started at 1), IN WATER: loses 0.01 per tick; 9 cells away, about 82 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 98 ticks to walk there and pick it
  item 3 at (9, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (15, 2): worth 0.3 (started at 1), IN WATER: loses 0.01 per tick; 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 109 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 98 ticks), after 7.6 s of thinking (77 ticks standing)
Result: ok, 175 ticks

Decision 4
Time: tick 484; at most 16 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (11, 3); 169 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (8, 4): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 4 cells away, about 42 ticks to walk there and pick it
  item 1 at (2, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 11 cells away, about 98 ticks to walk there and pick it
  item 3 at (9, 6): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 0 cells away, about 10 ticks to walk there and pick it
  item 6 at (13, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (15, 2): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 12 cells away, about 106 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 37 ticks), after 3.6 s of thinking (36 ticks standing)
Result: (the episode ended first)

## Room 108: final score 0.394, ended at tick 500 with health 100; 6 decisions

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
Chose: get item 7 (worth 8.0 now; about 18 ticks), after 1.4 s of thinking (15 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 35; at most 465 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 5 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks), after 5.5 s of thinking (55 ticks standing)
Result: ok, 22 ticks

Decision 3
Time: tick 112; at most 388 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 50 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 1.9 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 56 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 74 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 14 cells away, about 86 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 13.0; about 21 ticks), after 3.1 s of thinking (32 ticks standing)
Result: ok, 21 ticks

Decision 4
Time: tick 165; at most 335 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 13.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 90 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 52 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 18 cells away, about 110 ticks to walk there and pick it
  item 5 at (2, 10): worth 1.4 (started at 2), IN WATER: loses 0.02 per tick; 11 cells away, about 76 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 16 cells away, about 106 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 106 ticks), after 5.0 s of thinking (50 ticks standing)
Result: ok, 248 ticks

Decision 5
Time: tick 463; at most 37 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 0.0, not banked yet. Banked so far: 13.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 11 cells away, about 98 ticks to walk there and pick it
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 5 at (2, 10): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 13 cells away, about 114 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 85 ticks to walk there and bank
Chose: wait 10 ticks, after 2.3 s of thinking (23 ticks standing)
Result: ok, 10 ticks

Decision 6
Time: tick 496; at most 4 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 0.0, not banked yet. Banked so far: 13.0 of 33.0.
Flood: water spreads from a leak at (6, 7); 185 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 11 cells away, about 98 ticks to walk there and pick it
  item 1 at (6, 9): worth 0.0 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 74 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 0.0 (started at 1), IN WATER: loses 0.01 per tick; 1 cells away, about 18 ticks to walk there and pick it
  item 5 at (2, 10): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 13 cells away, about 114 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 85 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 0.0; about 85 ticks), after 1.7 s of thinking (17 ticks standing)
Result: (the episode ended first)

## Room 109: final score 0.000, ended at tick 120 with health 0; 3 decisions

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
Chose: get item 3 (worth 2.0 now; about 14 ticks), after 5.8 s of thinking (58 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (9, 8), health 96 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 9 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 50 ticks), after 4.0 s of thinking (41 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 113; at most 387 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (9, 8), health 14 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (15, 6); 16 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 2.0; no fire-free route, time unknown), after 5.6 s of thinking (56 ticks standing)
Result: (the episode ended first)

# The previous round's program

```python
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB9 = [(di, dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)]
INF = 10 ** 9


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()
        self.force_fire_home = False
        self.history = []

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

    # ---------- helpers ----------
    def _maps(self, obs):
        g = obs["grid"]
        opn = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        fl = obs.get("flood") or {}
        wet = set(tuple(c) for c in (fl.get("wet") or []))
        slow = fl.get("slow") or 1
        try:
            slow = float(slow)
        except Exception:
            slow = 1.0
        safe_from = g.get("safe_rows_from", 11)
        return opn, burning, wet, slow, safe_from

    def _home_dist(self, opn, burning, wet, slow, safe_from, tpc):
        passable = opn - burning
        dist = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                dist[c] = 0
                pq.append((0, c))
        heapq.heapify(pq)
        while pq:
            d, b = heapq.heappop(pq)
            if d > dist.get(b, INF):
                continue
            for di, dj in NB4:
                a = (b[0] + di, b[1] + dj)
                if a not in passable:
                    continue
                step = tpc * (slow if a in wet else 1)
                nd = d + step
                if nd < dist.get(a, INF):
                    dist[a] = nd
                    heapq.heappush(pq, (nd, a))
        return dist

    def _fire_dist(self, opn, burning, wet):
        dist = {}
        q = deque()
        for c in burning:
            dist[c] = 0
            q.append(c)
        while q:
            c = q.popleft()
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in opn and n not in wet and n not in dist:
                    dist[n] = dist[c] + 1
                    q.append(n)
        return dist

    def _eff_left(self, obs):
        tick = obs.get("tick", 0) or 0
        left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.history.append((tick, share))
        rate = 0.0
        if tick > 0 and share > 0:
            rate = share / float(tick)
            for t0, s0 in self.history:
                if tick - t0 >= 30:
                    r = (share - s0) / float(tick - t0)
                    if r > rate:
                        rate = r
                else:
                    break
            # keep history bounded but recent
            self.history = [h for h in self.history if tick - h[0] <= 80]
        if rate > 0:
            est = (end - share) / rate * 0.85
            return max(0.0, min(float(left), est))
        return float(left)

    def _item_home(self, cell, hd):
        best = INF
        for di, dj in NB9:
            c = (cell[0] + di, cell[1] + dj)
            v = hd.get(c, INF)
            if v < best:
                best = v
        return best

    # ---------- main ----------
    def _decide(self, obs):
        last, result = obs.get("last_command"), obs.get("last_result")
        if last is not None and result is not None and not result.get("done"):
            if last[0] == "home":
                if len(last) > 1 and last[1] is True:
                    if obs.get("bag"):
                        return ("wait", 3) if obs["robot"].get("in_safe") else ("home", True)
                else:
                    self.force_fire_home = True
            elif last[0] == "get" and len(last) > 1:
                self.skip.add(last[1])

        costs = obs.get("costs") or self.rules.get("costs") or {}
        tpc = costs.get("ticks_per_cell", 4)
        pick_t = costs.get("pick_ticks", 10)
        drop_t = costs.get("drop_ticks", 5)
        burn_loss = costs.get("item_loss_per_tick", 0.02)
        fl = obs.get("flood") or {}
        water_loss = fl.get("item_loss_per_tick") or 0.0

        opn, burning, wet, slow, safe_from = self._maps(obs)
        hd = self._home_dist(opn, burning, wet, slow, safe_from, tpc)
        fd = self._fire_dist(opn, burning, wet)
        eff_left = self._eff_left(obs)

        robot = obs["robot"]
        rc = tuple(robot["cell"])
        health = obs.get("health", 100) or 0
        bag = obs.get("bag") or []
        home = obs.get("home") or {}
        home_ticks = home.get("ticks")

        # candidate items
        cands = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or it["id"] in self.skip:
                continue
            if it.get("kind", "item") == "person":
                continue
            ttg = it.get("ticks_to_get")
            if ttg is None:
                continue
            val = it.get("value", 0) or 0
            start = it.get("start", val) or val
            rate = 0.0
            if it.get("burning"):
                rate = burn_loss * start
            elif it.get("in_water"):
                rate = water_loss * start
            va = val - rate * ttg
            if va < 0.15:
                continue
            cell = tuple(it["cell"])
            hb = self._item_home(cell, hd)
            if hb >= INF:
                continue
            threat = 1.0
            if fd.get(cell, INF) <= 3 and not it.get("burning"):
                threat += 0.3
            if not it.get("in_water"):
                for di, dj in NB4:
                    if (cell[0] + di, cell[1] + dj) in wet:
                        threat += 0.3
                        break
            cands.append((it, ttg, hb, va, threat, cell))

        # ----- carrying something -----
        if bag:
            if self.force_fire_home or home_ticks is None:
                self.force_fire_home = False
                return ("home", True)
            hr = hd.get(rc, home_ticks)
            if hr >= INF:
                hr = home_ticks
            robot_fire = fd.get(rc, INF)
            if health >= 60 and robot_fire >= 4:
                best, bscore = None, 0.0
                for it, ttg, hb, va, threat, cell in cands:
                    extra = ttg + hb - hr
                    if extra > 24 or ttg > 20:
                        continue
                    if fd.get(cell, INF) < 4:
                        continue
                    if ttg + hb + drop_t + 30 > eff_left:
                        continue
                    sc = va * threat / (max(extra, 0) + 4.0)
                    if sc > bscore:
                        best, bscore = it, sc
                if best is not None and bscore > 0.05:
                    return ("get", best["id"])
            return ("home",)

        # ----- empty bag -----
        if robot.get("in_fire") and not robot.get("in_safe"):
            target = self._escape(rc, opn, burning, hd)
            if target is not None:
                return ("go", target, True)

        best, bscore = None, 0.0
        for it, ttg, hb, va, threat, cell in cands:
            T = ttg + hb + drop_t
            margin = 15 + (10 if fd.get(cell, INF) <= 3 else 0)
            if T + margin > eff_left:
                continue
            sc = va * threat / (T + 10.0)
            if sc > bscore:
                best, bscore = it, sc
        if best is not None:
            return ("get", best["id"])

        # nothing worth fetching now
        anything = any(
            it.get("where") == "floor" and (it.get("value") or 0) > 0.15
            for it in obs.get("items", [])
        )
        if not anything or (obs.get("ticks_left") or 0) <= 5:
            return None
        if robot.get("in_safe") and not robot.get("in_fire"):
            return ("wait", 10)
        target = self._nearest_safe(rc, hd, safe_from)
        if target is not None and target != rc:
            return ("go", target)
        return ("wait", 10)

    def _escape(self, rc, opn, burning, hd):
        seen = {rc}
        q = deque([rc])
        fallback = None
        while q:
            c = q.popleft()
            if c != rc and c not in burning:
                if hd.get(c, INF) < INF:
                    return c
                if fallback is None:
                    fallback = c
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n in opn and n not in seen:
                    seen.add(n)
                    q.append(n)
        return fallback

    def _nearest_safe(self, rc, hd, safe_from):
        best, bd = None, INF
        for c, d in hd.items():
            if c[1] >= safe_from:
                m = abs(c[0] - rc[0]) + abs(c[1] - rc[1])
                if m < bd:
                    best, bd = c, m
        return best
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_more/flood/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.6452,
   "ticks": 424,
   "health": 0.0,
   "died": true,
   "decisions": 486,
   "illegal": 0,
   "raised": 0,
   "failed": 460,
   "seconds_per_decision": 0.00029,
   "slowest_decision": 0.00061,
   "commands": [
    "get 5",
    "home",
    "get 7",
    "home",
    "get 3",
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
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]",
    "go (13, 12) [no route]"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.635,
   "ticks": 311,
   "health": 80.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00039,
   "slowest_decision": 0.00058,
   "commands": [
    "get 6",
    "home",
    "get 2",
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
    "go (15, 11)",
    "wait 10",
    "wait 10"
   ]
  },
  "112": {
   "reflex": 0.5514,
   "score": 0.47,
   "ticks": 398,
   "health": 100.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00052,
   "slowest_decision": 0.0006,
   "commands": [
    "get 3",
    "get 6",
    "get 2",
    "home",
    "get 4",
    "home"
   ]
  },
  "113": {
   "reflex": 0.4324,
   "score": 0.4054,
   "ticks": 478,
   "health": 100.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.0005,
   "slowest_decision": 0.00074,
   "commands": [
    "get 6",
    "home",
    "get 3",
    "get 5",
    "home",
    "get 2",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.4541,
   "ticks": 500,
   "health": 100.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00053,
   "slowest_decision": 0.0006,
   "commands": [
    "get 6",
    "get 4",
    "get 5",
    "get 0",
    "home",
    "get 1",
    "home",
    "get 3",
    "home [episode over]"
   ]
  },
  "115": {
   "reflex": 0.2581,
   "score": 0.5806,
   "ticks": 345,
   "health": 42.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 10,
   "seconds_per_decision": 0.00035,
   "slowest_decision": 0.00059,
   "commands": [
    "get 0",
    "home",
    "get 1",
    "get 6",
    "get 2",
    "home",
    "get 5",
    "home True",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]",
    "go (1, 11) [no route]"
   ]
  },
  "116": {
   "reflex": 0.5833,
   "score": 0.6811,
   "ticks": 262,
   "health": 94.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00054,
   "slowest_decision": 0.00058,
   "commands": [
    "get 3",
    "get 1",
    "home",
    "get 4",
    "home",
    "get 2",
    "home",
    "get 0",
    "home"
   ]
  },
  "117": {
   "reflex": 0.7279,
   "score": 0.8008,
   "ticks": 298,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00054,
   "slowest_decision": 0.00058,
   "commands": [
    "get 6",
    "get 4",
    "get 5",
    "home",
    "get 1",
    "home",
    "get 0",
    "home"
   ]
  },
  "118": {
   "reflex": 0.5364,
   "score": 0.5364,
   "ticks": 373,
   "health": 94.0,
   "died": false,
   "decisions": 21,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00041,
   "slowest_decision": 0.00058,
   "commands": [
    "get 6",
    "home",
    "get 5",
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
  "119": {
   "reflex": 0.2857,
   "score": 0.5,
   "ticks": 309,
   "health": 64.0,
   "died": false,
   "decisions": 25,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00041,
   "slowest_decision": 0.00059,
   "commands": [
    "get 0",
    "get 6",
    "home",
    "get 7",
    "home",
    "get 2",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (11, 11)",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (11, 12)",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (12, 12)",
    "wait 10",
    "wait 10 [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.5709,
 "deaths": 1,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00045,
 "slowest_decision": 0.00074,
 "reflex_mean": 0.5041,
 "gap_to_reflex": 0.0668,
 "gap_interval": [
  0.0006,
  0.1411
 ],
 "ahead_level_behind": [
  5,
  2,
  3
 ]
}

# The task

The program will play the flood task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.