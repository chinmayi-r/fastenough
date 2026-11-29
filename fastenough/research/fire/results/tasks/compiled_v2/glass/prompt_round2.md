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


# A worked example that loads and plays (the reflex)

```python
"""Worked example of a program (firelab/programs.py): the official reflex, written against the observation.

It decides exactly as firelab.agents.reflex does (tested in firelab/test_programs.py), so the reflex's scores apply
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

# Recorded games of the slow agent on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.333, ended at tick 362 with health 70; 6 decisions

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
Chose: get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown), after 3.6 s of thinking (37 ticks standing)
Result: ok, 40 ticks

Decision 2
Time: tick 77; at most 423 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (5, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (13, 0): worth 0.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 4 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 8.0; no fire-free route, time unknown), after 4.2 s of thinking (43 ticks standing)
Result: ok, 45 ticks

Decision 3
Time: tick 165; at most 335 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 3 at (6, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown), after 4.9 s of thinking (49 ticks standing)
Result: no route, 4 ticks

Decision 4
Time: tick 218; at most 282 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 10), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 3 at (6, 1): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 43 ticks; no fire-free route to it that avoids glass
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 14 ticks), after 1.6 s of thinking (16 ticks standing)
Result: ok, 14 ticks

Decision 5
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (7, 9), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 8.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 4 cells, stepping on 1 piece(s)
  item 2 at (4, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 3 at (6, 1): worth 0.3 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 13 ticks; no fire-free route to it that avoids glass
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 13 ticks), after 5.0 s of thinking (50 ticks standing)
Result: ok, 13 ticks

Decision 6
Time: tick 311; at most 189 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (7, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 30.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (4, 1): worth 3.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 35 ticks; no fire-free route to it that avoids glass
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 42 ticks), after 3.7 s of thinking (38 ticks standing)
Result: episode over, 13 ticks

## Room 101: final score 0.562, ended at tick 308 with health 100; 5 decisions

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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 3.1 s of thinking (31 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 51; at most 449 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 3 cells, stepping on 1 piece(s)
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 3.8 s of thinking (38 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 119; at most 381 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks), after 5.5 s of thinking (55 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 184; at most 316 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.9 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 23 ticks; no fire-free route to it that avoids glass
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 18.0; about 21 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 21 ticks

Decision 5
Time: tick 225; at most 275 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 18.0 of 32.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (2, 4): worth 1.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 15 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 62 ticks), after 2.3 s of thinking (23 ticks standing)
Result: episode over, 60 ticks

## Room 102: final score 0.310, ended at tick 480 with health 100; 11 decisions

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
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 2.5 s of thinking (25 ticks standing)
Result: ok, 10 ticks

Decision 2
Time: tick 35; at most 465 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 1 at (6, 1): worth 4.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 40 ticks; no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 2 at (10, 2): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 26 ticks), after 5.3 s of thinking (53 ticks standing)
Result: ok, 28 ticks

Decision 3
Time: tick 116; at most 384 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 26 ticks), after 3.1 s of thinking (32 ticks standing)
Result: ok, 26 ticks

Decision 4
Time: tick 174; at most 326 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 1.9 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 19 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.3 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 7 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 9.0; about 25 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 25 ticks

Decision 5
Time: tick 206; at most 294 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 3.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 30 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6, walking through fire (worth 3.0 now; no fire-free route, time unknown), after 5.9 s of thinking (59 ticks standing)
Result: no route, 0 ticks

Decision 6
Time: tick 265; at most 235 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.3 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 5 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 5.5 s of thinking (55 ticks standing)
Result: ok, 10 ticks

Decision 7
Time: tick 330; at most 170 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 1.5 s of thinking (15 ticks standing)
Result: ok, 10 ticks

Decision 8
Time: tick 355; at most 145 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (8, 5) and sweep it (6 ticks to sweep), after 2.7 s of thinking (28 ticks standing)
Result: no route, 8 ticks

Decision 9
Time: tick 391; at most 109 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (7, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: wait 10 ticks, after 1.6 s of thinking (17 ticks standing)
Result: ok, 10 ticks

Decision 10
Time: tick 418; at most 82 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (7, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: wait 10 ticks, after 2.8 s of thinking (29 ticks standing)
Result: ok, 10 ticks

Decision 11
Time: tick 457; at most 43 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 45 % burns now.
You: cell (7, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: wait 10 ticks, after 1.5 s of thinking (16 ticks standing)
Result: episode over, 7 ticks

## Room 103: final score 0.000, ended at tick 235 with health 13; 4 decisions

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
Chose: get item 0, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown), after 3.4 s of thinking (34 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 62; at most 438 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (8, 3), health 31 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 7.2 s of thinking (72 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 152; at most 348 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (6, 3), health 31 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 11.0; no fire-free route, time unknown), after 6.5 s of thinking (66 ticks standing)
Result: no route, 0 ticks

Decision 4
Time: tick 218; at most 282 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (6, 3), health 31 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 11.0; no fire-free route, time unknown), after 4.4 s of thinking (44 ticks standing)
Result: (the episode ended first)

## Room 104: final score 0.636, ended at tick 328 with health 100; 7 decisions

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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 3.2 s of thinking (32 ticks standing)
Result: ok, 26 ticks

Decision 2
Time: tick 58; at most 442 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 10 ticks), after 3.7 s of thinking (38 ticks standing)
Result: ok, 10 ticks

Decision 3
Time: tick 106; at most 394 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 22 ticks), after 4.9 s of thinking (50 ticks standing)
Result: ok, 22 ticks

Decision 4
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 7 cells, stepping on 1 piece(s)
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 3.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 34 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 25 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 25 ticks

Decision 5
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.3 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 3 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks), after 2.5 s of thinking (25 ticks standing)
Result: ok, 30 ticks

Decision 6
Time: tick 264; at most 236 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (11, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 16.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 9 ticks), after 2.7 s of thinking (28 ticks standing)
Result: ok, 9 ticks

Decision 7
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 14 ticks), after 3.3 s of thinking (33 ticks standing)
Result: (the episode ended first)

## Room 105: final score 0.186, ended at tick 293 with health 2; 7 decisions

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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks), after 5.2 s of thinking (52 ticks standing)
Result: ok, 17 ticks

Decision 3
Time: tick 89; at most 411 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 13 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown), after 4.1 s of thinking (42 ticks standing)
Result: no route, 0 ticks

Decision 4
Time: tick 131; at most 369 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 3.4 s of thinking (34 ticks standing)
Result: no route, 0 ticks

Decision 5
Time: tick 165; at most 335 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 5.1 s of thinking (51 ticks standing)
Result: no route, 0 ticks

Decision 6
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 4.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 29 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 2.9 s of thinking (30 ticks standing)
Result: no route, 0 ticks

Decision 7
Time: tick 246; at most 254 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (9, 11), health 96 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 2 at (9, 3): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it that avoids glass
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk next to the glass on cell (11, 9) and sweep it (6 ticks to sweep), after 10.8 s of thinking (109 ticks standing)
Result: (the episode ended first)

## Room 106: final score 0.381, ended at tick 266 with health 100; 6 decisions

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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 3.2 s of thinking (33 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 2.3 s of thinking (24 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 106; at most 394 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 1 at (9, 8): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (9, 9): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 45 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 3.3 s of thinking (33 ticks standing)
Result: no route, 0 ticks

Decision 4
Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 1 at (9, 8): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (9, 9): worth 0.2 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 12 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 5.0 s of thinking (50 ticks standing)
Result: no route, 0 ticks

Decision 5
Time: tick 189; at most 311 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 1 ticks; no fire-free route to it that avoids glass
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 4.0 s of thinking (40 ticks standing)
Result: no route, 0 ticks

Decision 6
Time: tick 229; at most 271 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 4.1 s of thinking (42 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.421, ended at tick 402 with health 13; 5 decisions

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
Chose: get item 5, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown), after 2.3 s of thinking (23 ticks standing)
Result: ok, 52 ticks

Decision 2
Time: tick 75; at most 425 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (4, 3), health 85 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 3 at (9, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 8 cells, stepping on 1 piece(s)
  item 4 at (12, 2): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 8.0; no fire-free route, time unknown), after 6.0 s of thinking (60 ticks standing)
Result: ok, 61 ticks

Decision 3
Time: tick 196; at most 304 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (8, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 19.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 6 cells, stepping on 1 piece(s)
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 14 cells, stepping on 1 piece(s)
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 7 at (15, 2): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4, stepping on glass where it must (worth 5.0 now; no fire-free route, time unknown), after 3.0 s of thinking (31 ticks standing)
Result: ok, 54 ticks

Decision 4
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (11, 3), health 55 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 19.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 9 cells, stepping on 1 piece(s)
  item 3 at (9, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 5 cells, stepping on 1 piece(s)
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, stepping on glass where it must and bank the bag (worth 5.0; no fire-free route, time unknown), after 8.4 s of thinking (84 ticks standing)
Result: no route, 8 ticks

Decision 5
Time: tick 373; at most 127 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (9, 3), health 55 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 19.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 3 at (9, 6): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 6 at (13, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 5.0; no fire-free route, time unknown), after 5.6 s of thinking (56 ticks standing)
Result: (the episode ended first)

## Room 108: final score 0.394, ended at tick 500 with health 83; 10 decisions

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
Chose: get item 7 (worth 8.0 now; about 18 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 40; at most 460 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
  item 3 at (15, 8): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 4.9 s of thinking (50 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 111; at most 389 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 16 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 15 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks), after 2.4 s of thinking (25 ticks standing)
Result: ok, 30 ticks

Decision 4
Time: tick 166; at most 334 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (7, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 10 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 9 ticks), after 2.5 s of thinking (25 ticks standing)
Result: ok, 9 ticks

Decision 5
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it that avoids glass; over glass: 12 cells, stepping on 1 piece(s)
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass; over glass: 11 cells, stepping on 1 piece(s)
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6, stepping on glass where it must (worth 8.0 now; no fire-free route, time unknown), after 5.2 s of thinking (52 ticks standing)
Result: ok, 54 ticks

Decision 6
Time: tick 306; at most 194 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (10, 3), health 83 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 4.5 s of thinking (46 ticks standing)
Result: no route, 0 ticks

Decision 7
Time: tick 352; at most 148 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 3), health 83 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 3.4 s of thinking (34 ticks standing)
Result: no route, 0 ticks

Decision 8
Time: tick 386; at most 114 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (10, 3), health 83 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 5.7 s of thinking (57 ticks standing)
Result: no route, 0 ticks

Decision 9
Time: tick 443; at most 57 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (10, 3), health 83 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 3.9 s of thinking (39 ticks standing)
Result: no route, 0 ticks

Decision 10
Time: tick 482; at most 18 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (10, 3), health 83 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 13.0 of 33.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it that avoids glass
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it that avoids glass
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4 (worth 1.0 now; about 14 ticks), after 6.6 s of thinking (66 ticks standing)
Result: (the episode ended first)

## Room 109: final score 0.000, ended at tick 135 with health 0; 2 decisions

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
Chose: get item 3 (worth 2.0 now; about 18 ticks), after 5.1 s of thinking (52 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (10, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Glass: 12 cells have broken glass (g on the map). Each step onto one costs 15 health. Walking commands keep off glass unless they end with "glass". A sweep clears one cell from it or a cell next to it in 6 ticks.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it that avoids glass
  item 1 at (1, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it that avoids glass
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it that avoids glass
  item 5 at (0, 10): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it that avoids glass
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 21 ticks), after 6.7 s of thinking (68 ticks standing)
Result: (the episode ended first)

# The previous round's program

```python
"""Glass-task program: time-aware, glass-sweeping, batching rescue policy."""

import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
INF = float("inf")
BIG = 1e9


def _norm(c):
    if isinstance(c, (list, tuple)):
        return tuple(_norm(x) for x in c)
    return c


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.walk = costs.get("ticks_per_cell", 4) or 4
        self.pick_t = costs.get("pick_ticks", 10) or 10
        self.drop_t = costs.get("drop_ticks", 5) or 5
        self.loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.end_share = self.rules.get("end_share", 0.5) or 0.5
        self.fail_tick = {}
        self.fail_count = {}
        self.hist = []
        self.prev_burn = None
        self.prev_tick = None
        self.fire_tpc = 10.0

    # ------------------------------------------------------------ bookkeeping
    def _note_failure(self, obs, t):
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and isinstance(res, dict) and not res.get("done"):
            k = _norm(last)
            self.fail_tick[k] = t
            self.fail_count[k] = self.fail_count.get(k, 0) + 1

    def _bad(self, cmd, t):
        k = _norm(cmd)
        if self.fail_tick.get(k) == t:
            return True
        if k and k[0] in ("get", "clear") and self.fail_count.get(k, 0) >= 2:
            return True
        return False

    def _first_ok(self, cmds, t):
        for c in cmds:
            if c is not None and not self._bad(c, t):
                return c
        return None

    def decide(self, obs):
        t = obs.get("tick", 0) if isinstance(obs, dict) else 0
        try:
            self._note_failure(obs, t)
        except Exception:
            pass
        try:
            return self._decide(obs, t)
        except Exception:
            try:
                return self._fallback(obs, t)
            except Exception:
                return None

    def _fallback(self, obs, t):
        if obs.get("bag"):
            c = self._first_ok([("home",), ("home", "glass"), ("home", True), ("home", True, "glass")], t)
            return c if c is not None else ("wait", 5)
        best = None
        for it in obs.get("items", []):
            if it.get("where") == "floor" and (it.get("value") or 0) > 0 and it.get("ticks_to_get") is not None:
                c = ("get", it["id"])
                if not self._bad(c, t) and (best is None or it["value"] > best[0]):
                    best = (it["value"], c)
        return best[1] if best else None

    # ------------------------------------------------------------ geometry
    @staticmethod
    def _search(sources, passable, fire, glass, allow_fire, allow_glass):
        dist, par, h = {}, {}, []
        for s in sources:
            if s not in dist:
                dist[s] = 0
                par[s] = None
                h.append((0, s))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            for dx, dy in N4:
                nb = (c[0] + dx, c[1] + dy)
                if nb not in passable:
                    continue
                w = 1
                if nb in fire:
                    if not allow_fire:
                        continue
                    w += 40
                if nb in glass:
                    if not allow_glass:
                        continue
                    w += 60
                nd = d + w
                if nd < dist.get(nb, INF):
                    dist[nb] = nd
                    par[nb] = c
                    heapq.heappush(h, (nd, nb))
        return dist, par

    @staticmethod
    def _bfs8(src, cells):
        d = {c: 0 for c in src}
        q = deque(src)
        while q:
            c = q.popleft()
            for dx, dy in N8:
                nb = (c[0] + dx, c[1] + dy)
                if nb in cells and nb not in d:
                    d[nb] = d[c] + 1
                    q.append(nb)
        return d

    @staticmethod
    def _back(par, s, limit=1000):
        p, c, n = [], s, 0
        while c is not None and n < limit:
            p.append(c)
            c = par.get(c)
            n += 1
        return p  # s ... source

    # ------------------------------------------------------------ main
    def _decide(self, obs, t):
        g = obs["grid"]
        walls = set(tuple(c) for c in g.get("walls") or [])
        open_ = set(tuple(c) for c in g.get("open") or [])
        fire = set(tuple(c) for c in g.get("burning") or [])
        safe_from = g.get("safe_rows_from", 11)
        gi = obs.get("glass") or {}
        glass = set()
        for c in gi.get("cells") or []:
            if isinstance(c, (list, tuple)) and len(c) == 2:
                glass.add(tuple(c))
        sw = gi.get("swept")
        if isinstance(sw, (list, tuple)):
            for c in sw:
                if isinstance(c, (list, tuple)) and len(c) == 2:
                    glass.discard(tuple(c))
        damage = float(gi.get("damage", 15) or 0)
        sweep_t = gi.get("sweep_ticks", 6) or 6
        passable = (open_ | glass | fire) - walls
        robot = obs["robot"]
        rc = tuple(robot["cell"])
        passable.add(rc)
        health = obs.get("health", 100) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or self.end_share
        total = obs.get("total_value", 1.0) or 1.0
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0

        # --- fire spread speed (ticks per cell), measured over >= 20 ticks
        fireable = passable | fire
        if self.prev_burn is None:
            self.prev_burn, self.prev_tick = set(fire), t
        elif t - self.prev_tick >= 20:
            new = fire - self.prev_burn
            if new and self.prev_burn:
                dm = self._bfs8(self.prev_burn, fireable)
                md = max(dm.get(c, 1) for c in new)
                if md > 0:
                    est = (t - self.prev_tick) / float(md)
                    self.fire_tpc = min(25.0, max(4.0, 0.6 * self.fire_tpc + 0.4 * est))
            self.prev_burn, self.prev_tick = set(fire), t
        fd = self._bfs8(fire, fireable) if fire else {}
        tpc = self.fire_tpc

        def arr(c):
            d = fd.get(c)
            return BIG if d is None else d * tpc

        # --- time until the episode likely ends
        self.hist.append((t, share))
        ref = self.hist[0]
        for h in self.hist:
            if h[0] <= t - 30:
                ref = h
        rem = ticks_left
        if t > ref[0]:
            rate = (share - ref[1]) / float(t - ref[0])
            if rate > 1e-5:
                rem = min(rem, (end_share - share) / (rate * 1.5))
        rem = max(0.0, rem)

        # --- searches
        safe_cells = [c for c in passable if c[1] >= safe_from]
        safe_cool = [c for c in safe_cells if c not in fire]
        R0 = self._search([rc], passable, fire, glass, False, False)
        RG = self._search([rc], passable, fire, glass, False, True)
        RF = self._search([rc], passable, fire, glass, True, True)
        H0 = self._search(safe_cool, passable, fire, glass, False, False)
        HG = self._search(safe_cool, passable, fire, glass, False, True)
        HF = self._search(safe_cells, passable, fire, glass, True, True)

        walk, pick_t, drop_t = self.walk, self.pick_t, self.drop_t

        def ev(it, R, H, api_t):
            cx, cy = it["cell"]
            reach = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    c = (cx + dx, cy + dy)
                    if c in passable and c in R[0]:
                        reach.append(c)
            if not reach:
                return None
            s = min(reach, key=lambda c: (R[0][c], H[0].get(c, INF)))
            if s not in H[0]:
                return None
            p1 = list(reversed(self._back(R[1], s)))
            p2 = self._back(H[1], s)
            tg = api_t if api_t is not None else walk * (len(p1) - 1) + pick_t
            th = walk * (len(p2) - 1) + drop_t
            slack = BIG
            for i, c in enumerate(p1[1:], 1):
                slack = min(slack, arr(c) - walk * i)
            for j, c in enumerate(p2[1:], 1):
                slack = min(slack, arr(c) - (tg + walk * j))
            route = p1[1:] + p2[1:]
            gl = []
            for c in route:
                if c in glass and c not in gl:
                    gl.append(c)
            nf = sum(1 for c in route if c in fire)
            return {"t_get": tg, "t_home": th, "slack": slack, "glass": gl, "fire": nf}

        def vpick(it, tg):
            v = it.get("value", 0.0) or 0.0
            st = it.get("start", v) or v
            if it.get("burning"):
                v -= self.loss * st * tg
            else:
                a = arr(tuple(it["cell"]))
                if a < tg:
                    v -= self.loss * st * (tg - a)
            return max(0.0, v)

        floor = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and (it.get("value") or 0) > 0.05]

        # ============================== carrying something
        if bag:
            if rc[1] >= safe_from:
                c = self._first_ok([("home",), ("drop",)], t)
                return c if c is not None else ("wait", 2)
            home = obs.get("home") or {}
            ht = home.get("ticks") if isinstance(home, dict) else None
            if ht is not None:
                best = None
                if health >= 25 and not robot.get("in_fire"):
                    for it in floor:
                        api_t = it.get("ticks_to_get")
                        if api_t is None:
                            continue
                        e = ev(it, R0, H0, api_t)
                        if not e:
                            continue
                        trip = e["t_get"] + e["t_home"]
                        extra = trip - ht
                        if trip + 8 > rem:
                            continue
                        if extra > min(2 * e["t_home"] + 10, 90):
                            continue
                        need = 12 + 0.25 * trip + 25.0 * bag_value / total
                        if e["slack"] < need:
                            continue
                        v = vpick(it, e["t_get"])
                        if v < 0.3:
                            continue
                        sc = v / max(extra, 4)
                        cmd = ("get", it["id"])
                        if not self._bad(cmd, t) and (best is None or sc > best[0]):
                            best = (sc, cmd)
                cmds = ([best[1]] if best else []) + [("home",), ("home", "glass"),
                                                       ("home", True), ("home", True, "glass")]
                c = self._first_ok(cmds, t)
                return c if c is not None else ("wait", 5)
            # trapped: no clean route home
            hog = gi.get("home_over_glass")
            cmds = []
            if hog is not None:
                pieces = 1
                if isinstance(hog, dict):
                    pieces = hog.get("pieces", 1) or 1
                g0 = None
                if rc in HG[0]:
                    for c in self._back(HG[1], rc)[1:]:
                        if c in glass:
                            g0 = c
                            break
                if health > damage * pieces + 15:
                    cmds.append(("home", "glass"))
                    if g0 is not None:
                        cmds.append(("clear", g0))
                else:
                    if g0 is not None:
                        cmds.append(("clear", g0))
                    cmds.append(("home", "glass"))
            cmds += [("home", True), ("home", True, "glass")]
            c = self._first_ok(cmds, t)
            return c if c is not None else ("wait", 5)

        # ============================== empty bag
        opts = []
        time_blocked = False
        for it in floor:
            iid = it["id"]
            api_t = it.get("ticks_to_get")
            if api_t is not None:
                e = ev(it, R0, H0, api_t)
                hc = 0.0
                if e is None:
                    e = ev(it, R0, HG, api_t)
                    if e:
                        hc = damage * len(e["glass"])
                if e is None:
                    # trust the API for the way there; rough way back
                    a = arr(tuple(it["cell"]))
                    e = {"t_get": api_t, "t_home": api_t, "slack": a - api_t, "glass": [], "fire": 0}
                trip = e["t_get"] + e["t_home"]
                if trip + 8 > rem:
                    time_blocked = True
                    continue
                if e["slack"] < 0.1 * trip or health - hc < 25:
                    continue
                v = vpick(it, e["t_get"])
                if v > 0.05:
                    opts.append((v / max(trip, 1), [("get", iid)]))
                continue
            # needs glass
            e = ev(it, RG, HG, None)
            if e is not None:
                trip = e["t_get"] + e["t_home"]
                gl = e["glass"]
                v = vpick(it, e["t_get"])
                if v <= 0.05:
                    continue
                if gl:
                    n = len(gl)
                    extra = n * (sweep_t + 8)
                    step_ok = health - n * damage >= 30
                    if trip + extra + 8 <= rem and e["slack"] >= 0.1 * trip + extra:
                        cl = [("clear", gl[0])]
                        if step_ok:
                            cl.append(("get", iid, "glass"))
                        opts.append((v / (trip + extra), cl))
                    elif trip + 8 <= rem and step_ok and e["slack"] >= 0.1 * trip:
                        opts.append((0.9 * v / trip, [("get", iid, "glass")]))
                    else:
                        time_blocked = True
                else:
                    og = it.get("over_glass")
                    if og is not None and trip + 20 <= rem and health >= 45:
                        rc_south = rc[1] < 5
                        it_south = it["cell"][1] < 5
                        door = sorted([c for c in glass if c[1] == 5],
                                      key=lambda c: abs(c[0] - rc[0]) + abs(c[1] - rc[1]))
                        cl = []
                        if rc_south != it_south and door:
                            cl.append(("clear", door[0]))
                        cl.append(("get", iid, "glass"))
                        opts.append((0.8 * v / (trip + 12), cl))
                continue

        if not opts:
            # last resort: cross fire (and glass) for a worthwhile item
            for it in floor:
                if it.get("burning"):
                    continue
                e = ev(it, RF, HF, None)
                if e is None:
                    continue
                trip = e["t_get"] + e["t_home"]
                hc = 12.0 * e["fire"] + damage * len(e["glass"])
                v = vpick(it, e["t_get"])
                if v < 1.0 or trip + 10 > rem or health - hc < 35:
                    continue
                cmd = ("get", it["id"], True, "glass") if e["glass"] else ("get", it["id"], True)
                opts.append((v / trip, [cmd]))

        opts.sort(key=lambda o: -o[0])
        for sc, cmds in opts:
            c = self._first_ok(cmds, t)
            if c is not None:
                return c

        if robot.get("in_fire"):
            cands = [c for c in RF[0] if c not in fire]
            if cands:
                tgt = min(cands, key=lambda c: (RF[0][c], 0 if c[1] >= safe_from else 1))
                c = self._first_ok([("go", tgt, True), ("go", tgt, True, "glass")], t)
                if c is not None:
                    return c
        if floor and time_blocked and ticks_left > 10:
            return ("wait", 10)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "results/tasks/compiled_v2/glass/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.6452,
   "ticks": 242,
   "health": 98.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00212,
   "slowest_decision": 0.00227,
   "commands": [
    "get 0",
    "home",
    "get 7",
    "home",
    "get 3",
    "home",
    "get 5 True",
    "home"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 187,
   "health": 100.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00193,
   "slowest_decision": 0.00208,
   "commands": [
    "get 6",
    "home",
    "get 0",
    "home",
    "get 7",
    "get 2",
    "home"
   ]
  },
  "112": {
   "reflex": 0.5357,
   "score": 0.9286,
   "ticks": 317,
   "health": 85.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00218,
   "slowest_decision": 0.0024,
   "commands": [
    "get 3",
    "get 6",
    "get 2",
    "get 1",
    "get 5",
    "home",
    "clear (8, 5)",
    "get 4",
    "home",
    "get 7 True",
    "home glass"
   ]
  },
  "113": {
   "reflex": 0.4054,
   "score": 0.3146,
   "ticks": 193,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00204,
   "slowest_decision": 0.00248,
   "commands": [
    "get 3",
    "get 5",
    "home",
    "get 6 True",
    "home",
    "get 2 True glass",
    "home True [no route]",
    "home True glass [episode over]"
   ]
  },
  "114": {
   "reflex": 0.4444,
   "score": 0.3815,
   "ticks": 161,
   "health": 40.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00212,
   "slowest_decision": 0.00234,
   "commands": [
    "get 4",
    "get 5",
    "get 0",
    "home",
    "get 1",
    "home",
    "get 6 True",
    "home"
   ]
  },
  "115": {
   "reflex": 0.3226,
   "score": 0.5161,
   "ticks": 255,
   "health": 0.0,
   "died": true,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00206,
   "slowest_decision": 0.00255,
   "commands": [
    "get 0 True",
    "home",
    "get 4 True glass",
    "home glass",
    "get 1 True glass",
    "home True [no route]",
    "home True glass [episode over]"
   ]
  },
  "116": {
   "reflex": 0.6022,
   "score": 0.8056,
   "ticks": 291,
   "health": 32.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00212,
   "slowest_decision": 0.00236,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "home",
    "get 6 True glass",
    "home glass",
    "get 5 True glass",
    "home glass"
   ]
  },
  "117": {
   "reflex": 0.7083,
   "score": 0.875,
   "ticks": 299,
   "health": 28.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00212,
   "slowest_decision": 0.00239,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "get 5",
    "home",
    "clear (7, 5)",
    "get 0",
    "home",
    "get 2 True",
    "home glass [no route]",
    "home True"
   ]
  },
  "118": {
   "reflex": 0.3182,
   "score": 0.4545,
   "ticks": 236,
   "health": 8.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.002,
   "slowest_decision": 0.00229,
   "commands": [
    "get 5",
    "get 0",
    "get 1",
    "get 4",
    "home",
    "get 7 True glass",
    "home True [no route]",
    "home True glass"
   ]
  },
  "119": {
   "reflex": 0.1071,
   "score": 0.3929,
   "ticks": 155,
   "health": 24.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.002,
   "slowest_decision": 0.00238,
   "commands": [
    "get 7",
    "home",
    "get 2",
    "home",
    "get 0 True glass",
    "home True [no route]",
    "home True glass",
    "go (10, 11) True"
   ]
  }
 },
 "n": 10,
 "mean": 0.5964,
 "deaths": 2,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00207,
 "slowest_decision": 0.00255,
 "reflex_mean": 0.4739,
 "gap_to_reflex": 0.1225,
 "gap_interval": [
  0.0314,
  0.216
 ],
 "ahead_level_behind": [
  6,
  2,
  2
 ]
}

# The task

The program will play the glass task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.