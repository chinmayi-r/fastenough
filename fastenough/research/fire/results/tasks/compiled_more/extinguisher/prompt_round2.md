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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.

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

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item, X the extinguisher):
14 ==##############
13 ==#####=========
12 ================
11 ================
10 ................
 9 .........X......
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
I. walk to the extinguisher at (9, 9) and take it (1 cells, then 5 ticks)
J. take the extinguisher, then spray at cell (12, 2): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left)
K. wait 10 ticks

# Recorded games of the slow agent on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.567, ended at tick 362 with health 100; 7 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 5 (worth 8.0 now; about 42 ticks), after 3.3 s of thinking (33 ticks standing)
Result: ok, 40 ticks

Decision 2
Time: tick 73; at most 427 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 1.3 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 8 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks), after 2.5 s of thinking (26 ticks standing)
Result: ok, 14 ticks

Decision 3
Time: tick 113; at most 387 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 14 ticks), after 3.9 s of thinking (39 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 166; at most 334 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.0; about 45 ticks), after 1.5 s of thinking (15 ticks standing)
Result: ok, 45 ticks

Decision 5
Time: tick 226; at most 274 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.7 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 35 ticks; no fire-free route to it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 18 ticks), after 2.6 s of thinking (26 ticks standing)
Result: ok, 18 ticks

Decision 6
Time: tick 270; at most 230 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (7, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 15.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 13 ticks), after 7.0 s of thinking (71 ticks standing)
Result: ok, 13 ticks

Decision 7
Time: tick 354; at most 146 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 17.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 42 ticks), after 4.9 s of thinking (50 ticks standing)
Result: (the episode ended first)

## Room 101: final score 0.719, ended at tick 308 with health 100; 7 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.7 s of thinking (18 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 4.3 s of thinking (44 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 112; at most 388 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks), after 4.9 s of thinking (49 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 171; at most 329 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 1.4 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 36 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 18.0; about 21 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 21 ticks

Decision 5
Time: tick 199; at most 301 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 18.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.3 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 8 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (2, 4): worth 4.1 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 41 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 62 ticks), after 2.1 s of thinking (22 ticks standing)
Result: ok, 62 ticks

Decision 6
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 45 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 18.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 5 ticks), after 0.7 s of thinking (7 ticks standing)
Result: ok, 5 ticks

Decision 7
Time: tick 295; at most 205 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 23.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 48 ticks; no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0, walking through fire (worth 1.0 now; no fire-free route, time unknown), after 8.9 s of thinking (90 ticks standing)
Result: (the episode ended first)

## Room 102: final score 0.505, ended at tick 500 with health 70; 11 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 2.1 s of thinking (22 ticks standing)
Result: ok, 10 ticks

Decision 2
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 4.3 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 43 ticks; 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 30 ticks), after 5.7 s of thinking (58 ticks standing)
Result: ok, 28 ticks

Decision 3
Time: tick 118; at most 382 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 14 ticks), after 3.1 s of thinking (32 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 164; at most 336 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (9, 3), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.7, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 10.7; no fire-free route, time unknown), after 0.6 s of thinking (6 ticks standing)
Result: ok, 41 ticks

Decision 5
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (8, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.7 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (3, 4): worth 2.5 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 25 ticks; no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 42 ticks), after 3.2 s of thinking (32 ticks standing)
Result: ok, 42 ticks

Decision 6
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 8), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 10.7 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 3.0; about 17 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 17 ticks

Decision 7
Time: tick 308; at most 192 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 13.7 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 42 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 42 ticks

Decision 8
Time: tick 370; at most 130 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (9, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 13.7 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 1.0; about 21 ticks), after 0.6 s of thinking (6 ticks standing)
Result: ok, 21 ticks

Decision 9
Time: tick 397; at most 103 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (9, 11), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.7 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (8, 6): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left), after 1.8 s of thinking (19 ticks standing)
Result: ok, 29 ticks

Decision 10
Time: tick 445; at most 55 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (9, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.7 of 29.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (9, 3): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left), after 3.1 s of thinking (32 ticks standing)
Result: no route, 4 ticks

Decision 11
Time: tick 481; at most 19 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (8, 7), health 70 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.7 of 29.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (6, 7): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left), after 3.0 s of thinking (30 ticks standing)
Result: (the episode ended first)

## Room 103: final score 0.000, ended at tick 235 with health 10; 3 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 37.0.
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 0 (worth 8.0 now; about 30 ticks), after 4.3 s of thinking (43 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (8, 3), health 28 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 37.0.
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 8.4 s of thinking (84 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 173; at most 327 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (6, 3), health 28 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 11.0; no fire-free route, time unknown), after 11.5 s of thinking (115 ticks standing)
Result: (the episode ended first)

## Room 104: final score 0.697, ended at tick 328 with health 100; 9 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 4 (worth 8.0 now; about 22 ticks), after 1.8 s of thinking (19 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 39; at most 461 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 18 ticks), after 3.2 s of thinking (32 ticks standing)
Result: ok, 18 ticks

Decision 3
Time: tick 89; at most 411 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 18 ticks), after 2.6 s of thinking (26 ticks standing)
Result: ok, 18 ticks

Decision 4
Time: tick 133; at most 367 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 17 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 17 ticks

Decision 5
Time: tick 157; at most 343 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks), after 1.7 s of thinking (18 ticks standing)
Result: ok, 30 ticks

Decision 6
Time: tick 205; at most 295 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (11, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 16.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 7 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 9 ticks), after 3.3 s of thinking (33 ticks standing)
Result: ok, 9 ticks

Decision 7
Time: tick 247; at most 253 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 14 ticks), after 3.5 s of thinking (35 ticks standing)
Result: ok, 14 ticks

Decision 8
Time: tick 296; at most 204 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 21.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 5 ticks), after 2.1 s of thinking (22 ticks standing)
Result: ok, 5 ticks

Decision 9
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 23.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (10, 9) and take it (2 cells, then 5 ticks), after 3.1 s of thinking (32 ticks standing)
Result: (the episode ended first)

## Room 105: final score 0.558, ended at tick 276 with health 0; 5 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 1.4 s of thinking (14 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks), after 3.2 s of thinking (33 ticks standing)
Result: ok, 30 ticks

Decision 3
Time: tick 91; at most 409 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 1 (worth 8.0 now; about 22 ticks), after 6.1 s of thinking (61 ticks standing)
Result: ok, 22 ticks

Decision 4
Time: tick 174; at most 326 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (9, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 24.0; no fire-free route, time unknown), after 4.6 s of thinking (47 ticks standing)
Result: ok, 45 ticks

Decision 5
Time: tick 266; at most 234 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 45 % burns now.
You: cell (8, 11), health 20 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 8.0 now; no fire-free route, time unknown), after 5.8 s of thinking (59 ticks standing)
Result: (the episode ended first)

## Room 106: final score 0.381, ended at tick 266 with health 12; 4 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 2.1 s of thinking (21 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 49; at most 451 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 90; at most 410 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown), after 4.7 s of thinking (48 ticks standing)
Result: ok, 78 ticks

Decision 4
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (12, 3), health 12 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 8.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5 (worth 1.0 now; about 18 ticks), after 8.0 s of thinking (81 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.684, ended at tick 330 with health 0; 4 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 5 (worth 8.0 now; about 46 ticks), after 2.4 s of thinking (25 ticks standing)
Result: ok, 44 ticks

Decision 2
Time: tick 69; at most 431 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 38 ticks), after 3.2 s of thinking (33 ticks standing)
Result: ok, 38 ticks

Decision 3
Time: tick 140; at most 360 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 13.0; about 49 ticks), after 3.7 s of thinking (37 ticks standing)
Result: ok, 49 ticks

Decision 4
Time: tick 226; at most 274 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 13.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 26 ticks), after 12.6 s of thinking (127 ticks standing)
Result: (the episode ended first)

## Room 108: final score 0.667, ended at tick 500 with health 100; 10 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks), after 4.2 s of thinking (42 ticks standing)
Result: ok, 22 ticks

Decision 3
Time: tick 101; at most 399 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 10 ticks), after 2.3 s of thinking (23 ticks standing)
Result: ok, 10 ticks

Decision 4
Time: tick 134; at most 366 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.0; about 21 ticks), after 1.9 s of thinking (19 ticks standing)
Result: ok, 21 ticks

Decision 5
Time: tick 174; at most 326 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 16 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 42 ticks), after 4.1 s of thinking (41 ticks standing)
Result: ok, 42 ticks

Decision 6
Time: tick 257; at most 243 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (7, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 15.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 5.0; about 9 ticks), after 4.2 s of thinking (43 ticks standing)
Result: ok, 9 ticks

Decision 7
Time: tick 309; at most 191 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left), after 10.0 s of thinking (100 ticks standing)
Result: no route, 0 ticks

Decision 8
Time: tick 409; at most 91 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 26 ticks), after 1.1 s of thinking (12 ticks standing)
Result: ok, 26 ticks

Decision 9
Time: tick 447; at most 53 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 20.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 5 ticks), after 2.8 s of thinking (28 ticks standing)
Result: ok, 5 ticks

Decision 10
Time: tick 480; at most 20 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (11, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 4.7 s of thinking (47 ticks standing)
Result: (the episode ended first)

## Room 109: final score 0.000, ended at tick 120 with health 0; 3 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Chose: get item 3 (worth 2.0 now; about 14 ticks), after 4.2 s of thinking (42 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 56; at most 444 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 46 ticks), after 3.7 s of thinking (37 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 93; at most 407 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (9, 8), health 54 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: take the extinguisher, then spray at cell (8, 8): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left), after 8.4 s of thinking (85 ticks standing)
Result: (the episode ended first)

# The previous round's program

```python
"""Extinguisher-task program: fire-aware multi-pick fetching with extinguisher rescue."""
import math
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _bfs(sources, passable):
    dist = {}
    dq = deque()
    for s in sources:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n in passable and n not in dist:
                dist[n] = d
                dq.append(n)
    return dist


def _descend(dist, start):
    path = [start]
    c = start
    guard = 0
    while dist.get(c, 0) > 0 and guard < 500:
        d = dist[c]
        nxt = None
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if dist.get(n) == d - 1:
                nxt = n
                break
        if nxt is None:
            break
        path.append(nxt)
        c = nxt
        guard += 1
    return path


def _fire_path(start, goals, open_, burning):
    """Path with the fewest burning cells, then the shortest."""
    best = {start: 0}
    prev = {}
    h = [(0, start)]
    end = None
    while h:
        d, c = heapq.heappop(h)
        if d > best.get(c, INF):
            continue
        if c in goals:
            end = c
            break
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n not in open_:
                continue
            nd = d + 1 + (1000 if n in burning else 0)
            if nd < best.get(n, INF):
                best[n] = nd
                prev[n] = c
                heapq.heappush(h, (nd, n))
    if end is None:
        return None
    path = [end]
    guard = 0
    while path[-1] != start and guard < 1000:
        path.append(prev[path[-1]])
        guard += 1
    path.reverse()
    return path


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        c = self.rules.get("costs") or {}
        self.tpc = c.get("ticks_per_cell", 4)
        self.pick = c.get("pick_ticks", 10)
        self.drop = c.get("drop_ticks", 5)
        self.loss = c.get("item_loss_per_tick", 0.02)
        self.end_share = self.rules.get("end_share", 0.5)
        self.skip = {}
        self.spray_fail = set()
        self.no_take = False
        self.max_burn = 1
        self.hist = []
        self.commit = None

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
    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        grid = obs["grid"]
        open_ = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        safe_from = grid.get("safe_rows_from", 11)
        tpc, pick, drop, loss = self.tpc, self.pick, self.drop, self.loss
        robot = tuple(obs["robot"]["cell"])
        open_.add(robot)
        health = obs.get("health", 100) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or 0.5
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value") or 1.0
        ext = obs.get("extinguisher")

        # --- outcome of the last command
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                self.skip[last[1]] = tick
                if self.commit == last[1]:
                    self.commit = None
            elif kind == "spray" and len(last) > 1:
                try:
                    self.spray_fail.add(tuple(last[1]))
                except Exception:
                    pass
            elif kind == "take":
                self.no_take = True

        # --- fire speed and end-of-episode estimates
        self.max_burn = max(self.max_burn, len(burning))
        if tick < 15:
            tau = 18.0
        else:
            tau = tick * math.sqrt(2.0 / max(self.max_burn, 1))
            tau = min(25.0, max(7.0, tau))
        tau_s = max(5.0, 0.6 * tau)

        self.hist.append((tick, share))
        t_end = INF
        if share > 0.005 and tick > 10:
            quad = tick * (math.sqrt(end_share / share) - 1.0)
            lin = INF
            for t0, s0 in self.hist:
                if tick - t0 <= 80 and tick - t0 >= 20:
                    rate = (share - s0) / float(tick - t0)
                    if rate > 0:
                        lin = (end_share - share) / rate
                    break
            t_end = min(quad, 0.85 * lin)
        budget = min(float(ticks_left), t_end)

        passable_fire = open_ | burning
        df = _bfs(list(burning), passable_fire)
        free = open_ - burning
        dr = _bfs([robot], free)
        safe_cells = [c for c in open_ if c[1] >= safe_from and c not in burning]
        dh = _bfs(safe_cells, free)

        def tf(c):
            d = df.get(c)
            return INF if d is None else d * tau_s

        held = bool(ext and ext.get("held"))
        charges = (ext.get("charges") or 0) if ext else 0
        ext_near = bool(ext and not held and ext.get("cells_away") is not None and ext["cells_away"] <= 6)
        can_spray = bool(ext) and charges > 0 and (held or ext_near)

        # --- candidate items
        cands = []
        for it in obs.get("items", []):
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0.05:
                continue
            if it.get("kind") == "person":
                continue
            iid = it["id"]
            if iid in self.skip and tick - self.skip[iid] < 25:
                continue
            if it.get("ticks_to_get") is None:
                continue
            ic = tuple(it["cell"])
            reach = [(ic[0] + a, ic[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            reach = [c for c in reach if c in dr]
            if not reach:
                continue
            p = min(reach, key=lambda c: (dr[c], dh.get(c, 999)))
            if p not in dh:
                continue
            g = it["ticks_to_get"]
            path_to = list(reversed(_descend(dr, p)))
            ct = [(c, k * tpc) for k, c in enumerate(path_to)]
            t_arr = (len(path_to) - 1) * tpc
            ct.append((p, t_arr + pick))
            t0 = t_arr + pick
            hp = _descend(dh, p)
            ct += [(c, t0 + k * tpc) for k, c in enumerate(hp)]
            sl = INF
            for c, t in ct[1:]:
                sl = min(sl, tf(c) - t)
            ret = dh[p] * tpc + drop
            tot = g + ret
            v = it["value"]
            start_v = it.get("start", v) or v
            if it.get("burning"):
                v -= loss * start_v * g
            elif tf(ic) < g:
                v -= loss * start_v * (g - tf(ic))
            if v <= 0.05:
                continue
            tfi = tf(ic)
            urg = 1.0 if tfi == INF else 1.0 + max(0.0, 1.0 - tfi / 120.0)
            cands.append({"id": iid, "v": v, "g": g, "ret": ret, "tot": tot,
                          "sl": sl, "urg": urg, "p": p, "dhp": dh[p]})

        # ================= bag carried =================
        if bag:
            home = obs.get("home") or {}
            home_t = home.get("ticks")
            if home_t is None:
                return self._rescue(robot, open_, burning, safe_from, health, can_spray)
            if home_t + 5 >= budget:
                return ("home",)
            pad = 6.0 + 30.0 * bag_value / total
            best, bs = None, 0.0
            if len(bag) < 6:
                for c in cands:
                    if c["sl"] < pad or c["tot"] + 10 > budget:
                        continue
                    if c["v"] < 0.08 * bag_value:
                        continue
                    extra = c["tot"] - home_t
                    solo = 2 * c["dhp"] * tpc + pick + drop
                    if extra > solo + 8:
                        continue
                    s = c["v"] * c["urg"] / max(extra, 5.0)
                    if s > bs:
                        best, bs = c, s
            if best is not None:
                return ("get", best["id"])
            return ("home",)

        # ================= empty bag =================
        if robot in burning:
            goals = set(safe_cells) if safe_cells else set(c for c in open_ if c not in burning)
            path = _fire_path(robot, goals, open_, burning)
            if path and len(path) > 1:
                for c in path[1:]:
                    if c not in burning:
                        return ("go", c, True)
                return ("go", path[-1], True)

        # take the extinguisher early if it is close
        if ext and not held and charges > 0 and not self.no_take:
            ca = ext.get("cells_away")
            if ca is not None and ca <= 3 and tick < 120:
                return ("take",)

        # committed after a spray that opened a route
        if self.commit is not None:
            for c in cands:
                if c["id"] == self.commit and c["tot"] + 5 <= budget:
                    self.commit = None
                    return ("get", c["id"])
            self.commit = None

        safe_c = [c for c in cands if c["sl"] >= 4 and c["tot"] + 8 <= budget]
        if safe_c:
            best = max(safe_c, key=lambda c: c["v"] * c["urg"] / max(c["tot"], 1.0))
            return ("get", best["id"])

        loose = min(float(ticks_left), t_end / 0.85 if t_end < INF else INF)
        risky = [c for c in cands if c["tot"] + 4 <= loose]
        if risky:
            best = max(risky, key=lambda c: c["v"] * c["urg"] / max(c["tot"], 1.0)
                       / (1.0 + max(0.0, -c["sl"]) / 20.0))
            return ("get", best["id"])

        # spray open a route to a valuable blocked item
        if can_spray and budget > 60:
            blocked = [it for it in obs.get("items", [])
                       if it.get("where") == "floor" and (it.get("value") or 0) >= max(2.0, 0.06 * total)
                       and it.get("kind") != "person"]
            blocked.sort(key=lambda it: -it["value"])
            for it in blocked[:3]:
                ic = tuple(it["cell"])
                goals = set((ic[0] + a, ic[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
                goals = set(c for c in goals if c in open_ and c not in burning)
                if not goals:
                    continue
                path = _fire_path(robot, goals, open_, burning)
                if not path:
                    continue
                nb = sum(1 for c in path[1:] if c in burning)
                if nb == 0 or nb > 4:
                    continue
                f = next(k for k, c in enumerate(path) if c in burning)
                target = path[min(f + 1, len(path) - 1)]
                if target in self.spray_fail:
                    continue
                self.commit = it["id"]
                return ("spray", target)

        left = [it for it in obs.get("items", []) if it.get("where") == "floor" and (it.get("value") or 0) > 0.05]
        if left and ticks_left > 40:
            return ("wait", 10)
        return None

    # ------------------------------------------------------------------
    def _rescue(self, robot, open_, burning, safe_from, health, can_spray):
        goals = set(c for c in open_ if c[1] >= safe_from and c not in burning)
        if not goals:
            goals = set(c for c in open_ if c[1] >= safe_from)
        path = _fire_path(robot, goals, open_, burning) if goals else None
        if not path:
            return ("home", True)
        nb = sum(1 for c in path if c in burning)
        if nb == 0:
            return ("home", True)
        if nb * 10 + 20 < health:
            return ("home", True)
        if can_spray:
            f = next(k for k, c in enumerate(path) if c in burning)
            target = path[min(f + 1, len(path) - 1)]
            if f == 0:
                target = path[min(2, len(path) - 1)]
            if target not in self.spray_fail:
                return ("spray", target)
            return ("spray", target, True) if (target, "T") not in self.spray_fail else ("home", True)
        return ("home", True)
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_more/extinguisher/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.6452,
   "ticks": 374,
   "health": 34.0,
   "died": false,
   "decisions": 25,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00073,
   "slowest_decision": 0.00107,
   "commands": [
    "take",
    "get 5",
    "get 3",
    "get 7",
    "home",
    "get 0",
    "home",
    "spray (7, 4) [no route]",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (8, 8) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (7, 10) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (6, 10) True",
    "wait 10 [episode over]"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 268,
   "health": 100.0,
   "died": false,
   "decisions": 15,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00056,
   "slowest_decision": 0.00086,
   "commands": [
    "take",
    "get 6",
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
    "wait 10 [episode over]"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 0.9286,
   "ticks": 231,
   "health": 100.0,
   "died": false,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00066,
   "slowest_decision": 0.00077,
   "commands": [
    "take",
    "get 3",
    "get 6",
    "get 2",
    "get 4",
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
   "ticks": 239,
   "health": 28.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00082,
   "slowest_decision": 0.00129,
   "commands": [
    "take",
    "get 6",
    "get 3",
    "get 5",
    "home",
    "get 2 [no route]",
    "spray (8, 6)",
    "wait 10",
    "wait 10",
    "get 2",
    "home True [episode over]"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.8148,
   "ticks": 386,
   "health": 16.0,
   "died": false,
   "decisions": 23,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00051,
   "slowest_decision": 0.00076,
   "commands": [
    "take",
    "get 6",
    "get 5",
    "get 4",
    "get 7",
    "home",
    "get 1",
    "home",
    "get 0",
    "home",
    "spray (7, 8)",
    "get 3 [no route]",
    "spray (7, 4)",
    "get 2",
    "home True",
    "go (8, 11) True",
    "wait 10",
    "go (9, 11) True",
    "wait 10",
    "go (10, 11) True",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "115": {
   "reflex": 0.5161,
   "score": 0.5806,
   "ticks": 293,
   "health": 0.0,
   "died": true,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00063,
   "slowest_decision": 0.00082,
   "commands": [
    "take",
    "get 0",
    "home",
    "get 7",
    "home",
    "get 4",
    "home [no route]",
    "home True",
    "go (3, 11) True",
    "wait 10",
    "go (2, 11) True",
    "wait 10 [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.7644,
   "ticks": 360,
   "health": 72.0,
   "died": false,
   "decisions": 23,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00051,
   "slowest_decision": 0.00077,
   "commands": [
    "take",
    "get 3",
    "get 1",
    "get 4",
    "home",
    "get 2",
    "home",
    "get 6",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (11, 12) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (12, 12) True",
    "wait 10"
   ]
  },
  "117": {
   "reflex": 0.8333,
   "score": 0.9583,
   "ticks": 280,
   "health": 100.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00065,
   "slowest_decision": 0.00075,
   "commands": [
    "take",
    "get 6",
    "get 4",
    "get 1",
    "get 0",
    "get 7",
    "home",
    "get 5",
    "home",
    "get 2",
    "home"
   ]
  },
  "118": {
   "reflex": 0.6818,
   "score": 0.5,
   "ticks": 322,
   "health": 68.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00067,
   "slowest_decision": 0.00081,
   "commands": [
    "take",
    "get 0",
    "get 5",
    "get 1",
    "get 4",
    "home",
    "spray (8, 2)",
    "get 2",
    "home",
    "get 7",
    "home True"
   ]
  },
  "119": {
   "reflex": 0.2857,
   "score": 0.3929,
   "ticks": 296,
   "health": 54.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00068,
   "slowest_decision": 0.0008,
   "commands": [
    "take",
    "get 7",
    "get 2",
    "home",
    "get 0",
    "home True",
    "go (8, 12) True",
    "spray (8, 6)",
    "get 1 [no route]",
    "spray (9, 3)",
    "get 4",
    "home [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.664,
 "deaths": 1,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00064,
 "slowest_decision": 0.00129,
 "reflex_mean": 0.6255,
 "gap_to_reflex": 0.0385,
 "gap_interval": [
  -0.0581,
  0.143
 ],
 "ahead_level_behind": [
  5,
  3,
  2
 ]
}

# The task

The program will play the extinguisher task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.