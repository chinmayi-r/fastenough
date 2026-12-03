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

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.733, ended at tick 362 with health 100; 24 decisions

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
Chose: get item 5 (worth 8.0 now; about 42 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 40 ticks

Decision 2
Time: tick 40; at most 460 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 6.6 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 41 ticks; 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 3
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 4.3 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 27 ticks; 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 4
Time: tick 68; at most 432 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 2.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 13 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 5
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 58 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 58 ticks

Decision 6
Time: tick 140; at most 360 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 26 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 26 ticks

Decision 7
Time: tick 166; at most 334 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 6 at (2, 6): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 22 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 22 ticks

Decision 8
Time: tick 188; at most 312 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 21 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 21 ticks

Decision 9
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 10
Time: tick 219; at most 281 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 11
Time: tick 229; at most 271 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 12
Time: tick 239; at most 261 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 13
Time: tick 249; at most 251 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 14
Time: tick 259; at most 241 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 15
Time: tick 269; at most 231 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 16
Time: tick 279; at most 221 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 17
Time: tick 289; at most 211 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 18
Time: tick 299; at most 201 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 19
Time: tick 309; at most 191 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 20
Time: tick 319; at most 181 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 21
Time: tick 329; at most 171 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 22
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 23
Time: tick 349; at most 151 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 24
Time: tick 359; at most 141 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 49 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: episode over, 3 ticks

## Room 101: final score 0.969, ended at tick 308 with health 36; 9 decisions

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
Chose: get item 7 (worth 5.0 now; about 50 ticks) (expected final score 0.940; letting the simple rule finish from here: 0.812)
Result: ok, 48 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 32.0.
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
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 32.0.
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
Time: tick 116; at most 384 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 42 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.930)
Result: ok, 42 ticks

Decision 5
Time: tick 158; at most 342 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 10 ticks

Decision 6
Time: tick 168; at most 332 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 10 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 10 ticks

Decision 7
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 70 ticks

Decision 8
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (14, 9), health 88 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 31.0; about 13 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: ok, 13 ticks

Decision 9
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (14, 11), health 88 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 32.0.
Items on the floor:
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: episode over, 47 ticks

## Room 102: final score 0.828, ended at tick 480 with health 100; 36 decisions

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
Chose: get item 0 (worth 5.0 now; about 30 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.388)
Result: ok, 28 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 4.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 47 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 26 ticks) (expected final score 0.655; letting the simple rule finish from here: 0.552)
Result: ok, 26 ticks

Decision 3
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 2.1 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 21 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.784; letting the simple rule finish from here: 0.655)
Result: ok, 38 ticks

Decision 4
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 10 ticks) (expected final score 0.772; letting the simple rule finish from here: 0.772)
Result: ok, 10 ticks

Decision 5
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 34 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 34 ticks

Decision 6
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 10 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 7
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 34 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 34 ticks

Decision 8
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 21 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 21 ticks

Decision 9
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 10
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 58 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 11
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 48 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 12
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 38 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 13
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 28 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 14
Time: tick 251; at most 249 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 18 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 15
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 8 ticks left until the deadline (tick 269).
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 16
Time: tick 271; at most 229 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 17
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 18
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 19
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 20
Time: tick 311; at most 189 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 21
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 22
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 23
Time: tick 341; at most 159 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 24
Time: tick 351; at most 149 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 25
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

(11 later decisions not shown)

## Room 103: final score 0.297, ended at tick 235 with health 58; 7 decisions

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
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.149; letting the simple rule finish from here: 0.122)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 37.0.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 14 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 11.0; about 45 ticks) (expected final score 0.223; letting the simple rule finish from here: 0.223)
Result: ok, 49 ticks

Decision 4
Time: tick 99; at most 401 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (4, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 19 cells away, about 86 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 17 cells away, about 78 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 86 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: no route, 8 ticks

Decision 5
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (4, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 2, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 78 ticks

Decision 6
Time: tick 185; at most 315 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 11.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 7 (worth 8.0 now; about 10 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: ok, 10 ticks

Decision 7
Time: tick 195; at most 305 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 11.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 3.0 now; about 58 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: episode over, 40 ticks

## Room 104: final score 0.849, ended at tick 328 with health 100; 16 decisions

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
Chose: get item 0 (worth 2.0 now; about 46 ticks) (expected final score 0.844; letting the simple rule finish from here: 0.788)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 42 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 42 ticks

Decision 3
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 18 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 18 ticks

Decision 4
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 5
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 42 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 42 ticks

Decision 6
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (3, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 3.2 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 32 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 22 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.846)
Result: ok, 22 ticks

Decision 7
Time: tick 202; at most 298 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 1.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 10 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 38 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 38 ticks

Decision 8
Time: tick 240; at most 260 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 28.0; about 13 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 13 ticks

Decision 9
Time: tick 253; at most 247 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 10
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 11
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 12
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 13
Time: tick 293; at most 207 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 14
Time: tick 303; at most 197 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 15
Time: tick 313; at most 187 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 16
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: episode over, 5 ticks

## Room 105: final score 0.581, ended at tick 155 with health 100; 60 decisions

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
Chose: get item 2 (worth 8.0 now; about 26 ticks) (expected final score 0.477; letting the simple rule finish from here: 0.279)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 42 ticks) (expected final score 0.634; letting the simple rule finish from here: 0.477)
Result: ok, 42 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (3, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 43.0.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 10 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: ok, 10 ticks

Decision 4
Time: tick 76; at most 424 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (3, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 54 ticks left until the deadline (tick 130).
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 62 ticks) (expected final score 0.291; letting the simple rule finish from here: 0.282)
Result: ok, 62 ticks

Decision 5
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 6
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 7
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 8
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 9
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 10
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 11
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 12
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 13
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 14
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 15
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 16
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 17
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 18
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 19
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 20
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 21
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 22
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 23
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 24
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

Decision 25
Time: tick 138; at most 362 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 106: final score 0.476, ended at tick 259 with health 0; 9 decisions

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
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.230)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 14 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 14 ticks

Decision 3
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 17 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 17 ticks

Decision 4
Time: tick 41; at most 459 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 2.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 42 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 42 ticks

Decision 5
Time: tick 83; at most 417 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 2.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 21 ticks

Decision 6
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 78 ticks

Decision 7
Time: tick 182; at most 318 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (12, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 3.0 now; about 50 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: no route, 16 ticks

Decision 8
Time: tick 198; at most 302 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (10, 1), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 21.0.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0, walking through fire (worth 3.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 34 ticks

Decision 9
Time: tick 232; at most 268 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (4, 1), health 28 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 10.0 of 21.0.
Items on the floor:
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: episode over, 27 ticks

## Room 107: final score 1.000, ended at tick 402 with health 44; 23 decisions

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
Chose: get item 5 (worth 8.0 now; about 46 ticks) (expected final score 0.658; letting the simple rule finish from here: 0.658)
Result: ok, 44 ticks

Decision 2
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
Chose: get item 7 (worth 1.0 now; about 50 ticks) (expected final score 0.974; letting the simple rule finish from here: 0.908)
Result: ok, 50 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (14, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 14 ticks) (expected final score 0.934; letting the simple rule finish from here: 0.934)
Result: ok, 14 ticks

Decision 4
Time: tick 108; at most 392 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 10 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.947)
Result: ok, 10 ticks

Decision 5
Time: tick 118; at most 382 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 50 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.947)
Result: ok, 50 ticks

Decision 6
Time: tick 168; at most 332 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 19.0.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 38 ticks) (expected final score 1.000; letting the simple rule finish from here: 0.967)
Result: ok, 38 ticks

Decision 7
Time: tick 206; at most 294 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 23 ticks left until the deadline (tick 229).
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 10 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 8
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 13 ticks left until the deadline (tick 229).
Items on the floor:
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 26 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 26 ticks

Decision 9
Time: tick 242; at most 258 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 8 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 19.0; about 21 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 21 ticks

Decision 10
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 11
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 12
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 13
Time: tick 293; at most 207 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 14
Time: tick 303; at most 197 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 15
Time: tick 313; at most 187 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 16
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 17
Time: tick 333; at most 167 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 18
Time: tick 343; at most 157 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 19
Time: tick 353; at most 147 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 20
Time: tick 363; at most 137 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 21
Time: tick 373; at most 127 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 22
Time: tick 383; at most 117 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (10, 11), health 82 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 23
Time: tick 393; at most 107 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (10, 11), health 62 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: episode over, 9 ticks

## Room 108: final score 0.925, ended at tick 305 with health 100; 60 decisions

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
Chose: get item 6 (worth 8.0 now; about 38 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.939)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 46 ticks) (expected final score 0.955; letting the simple rule finish from here: 0.939)
Result: ok, 46 ticks

Decision 3
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The ALARM IS ON: 31 ticks left until the deadline (tick 113).
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 66 ticks) (expected final score 0.925; letting the simple rule finish from here: 0.910)
Result: ok, 66 ticks

Decision 4
Time: tick 148; at most 352 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: ok, 30 ticks

Decision 5
Time: tick 178; at most 322 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 21.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 38 ticks) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: ok, 38 ticks

Decision 6
Time: tick 216; at most 284 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (14, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 26.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 14 ticks) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: ok, 14 ticks

Decision 7
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 28.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 62 ticks) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: ok, 62 ticks

Decision 8
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 9
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 10
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 11
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 12
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 13
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 14
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 15
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 16
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 17
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 18
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 19
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 20
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 21
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 22
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 23
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 24
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

Decision 25
Time: tick 292; at most 208 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.5, not banked yet. Banked so far: 0.0 of 33.0.
Alarm: at a tick you are not told, between 100 and 300, the doorway in the wall across the room shuts for good. The alarm (sound) goes off 60 ticks before that.
  The deadline has passed. The doorway is SHUT.
Items on the floor:
  item 4 at (12, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 4, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.925; letting the simple rule finish from here: 0.925)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 109: final score 0.539, ended at tick 276 with health 0; 8 decisions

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
Chose: get item 4 (worth 3.0 now; about 22 ticks) (expected final score 0.500; letting the simple rule finish from here: 0.179)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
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
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3 (worth 2.0 now; about 46 ticks) (expected final score 0.606; letting the simple rule finish from here: 0.583)
Result: ok, 54 ticks

Decision 5
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 10), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.1, not banked yet. Banked so far: 0.0 of 28.0.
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
Time: tick 190; at most 310 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 10.1, not banked yet. Banked so far: 0.0 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 14 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 14 ticks

Decision 7
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (1, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.1, not banked yet. Banked so far: 0.0 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.1; about 17 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 17 ticks

Decision 8
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (1, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.1 of 28.0.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: episode over, 55 ticks

# The previous round's program

```python
"""Fire / lockdown program, version 4.

Collects several items per trip (as the planner does), but every pick must leave a margin to get
home before the predicted end (fire share, tick cap, alarm deadline) and, for items beyond the
partition, to cross the doorway before it may shut. Fire is crossed only with an empty bag and a
health budget for the way there and back. Failed commands are remembered so nothing loops.
"""
import heapq


def _t(c):
    return (int(c[0]), int(c[1]))


def _key(cmd):
    out = []
    for x in cmd:
        if isinstance(x, (list, tuple)):
            out.append(tuple(x))
        else:
            out.append(x)
    return tuple(out)


class Policy:
    def __init__(self, rules):
        self.rules = rules if isinstance(rules, dict) else {}
        costs = self.rules.get("costs") or {}
        self.tpc = float(costs.get("ticks_per_cell", 4) or 4)
        self.pick_t = float(costs.get("pick_ticks", 10) or 10)
        self.drop_t = float(costs.get("drop_ticks", 5) or 5)
        self.hloss = float(costs.get("health_loss_per_tick", 2.0) or 2.0)
        self.iloss = float(costs.get("item_loss_per_tick", 0.02) or 0.02)
        self.skip = set()
        self.skip_fire = set()
        self.failed = set()
        self.hist = []
        self.last_tick = None
        self.same = 0

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            tick = int(obs.get("tick", 0) or 0)
        except Exception:
            tick = 0
        if tick == self.last_tick:
            self.same += 1
        else:
            self.same = 0
        self.last_tick = tick
        if self.same > 15:
            try:
                if (obs.get("ticks_left") or 0) > 1:
                    return ("wait", 1)
            except Exception:
                pass
            return None
        try:
            return self._decide(obs, tick)
        except Exception:
            try:
                if obs.get("bag") and (("home",), tick) not in self.failed:
                    self.failed.add((("home",), tick))
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------ helpers
    def _search(self, sources, open_, burning, allow_fire):
        dist, par, h = {}, {}, []
        for s in sources:
            if s not in open_:
                continue
            b = s in burning
            if b and not allow_fire:
                continue
            d = (1 if b else 0, 0)
            if s not in dist or d < dist[s]:
                dist[s] = d
                par[s] = None
                heapq.heappush(h, (d[0], d[1], s))
        while h:
            f, st, u = heapq.heappop(h)
            if dist.get(u) != (f, st):
                continue
            i, j = u
            for v in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if v not in open_:
                    continue
                b = v in burning
                if b and not allow_fire:
                    continue
                nd = (f + (1 if b else 0), st + 1)
                od = dist.get(v)
                if od is None or nd < od:
                    dist[v] = nd
                    par[v] = u
                    heapq.heappush(h, (nd[0], nd[1], v))
        return dist, par

    @staticmethod
    def _best(dmap, cells):
        best = None
        for c in cells:
            d = dmap.get(c)
            if d is not None and (best is None or d < best):
                best = d
        return best

    def _ok(self, cmd, tick):
        return (_key(cmd), tick) not in self.failed

    def _spray_cmd(self, obs, open_, burning, safe_all, rob, tick):
        ext = obs.get("extinguisher")
        if not isinstance(ext, dict):
            return None
        if not (ext.get("charges") or 0) > 0:
            return None
        if not (ext.get("held") or ext.get("cells_away") is not None):
            return None
        dist, par = self._search(safe_all, open_, burning, True)
        if rob not in dist or dist[rob][0] < 2:
            return None
        u = par.get(rob)
        while u is not None:
            if u in burning:
                cmd = ("spray", (u[0], u[1]))
                return cmd if self._ok(cmd, tick) else None
            u = par.get(u)
        return None

    def _home(self, obs, tick, h_now, glass_on, open_, burning, safe_all, rob):
        opts = []
        if h_now is not None:
            opts.append(("home",))
        if glass_on:
            opts.append(("home", "glass"))
        sp = self._spray_cmd(obs, open_, burning, safe_all, rob, tick)
        if sp is not None:
            opts.append(sp)
        opts.append(("home", True))
        if glass_on:
            opts.append(("home", True, "glass"))
        for o in opts:
            if self._ok(o, tick):
                return o
        return ("wait", 5)

    # ------------------------------------------------------------------ main
    def _decide(self, obs, tick):
        # record failures
        last = obs.get("last_command")
        res = obs.get("last_result") or {}
        if last is not None and res and not res.get("done", True):
            self.failed.add((_key(last), tick))
            if last[0] == "get" and len(last) > 1:
                if True in list(last[2:]):
                    self.skip_fire.add(last[1])
                self.skip.add(last[1])

        g = obs.get("grid") or {}
        open_ = set(_t(c) for c in (g.get("open") or []))
        burning = set(_t(c) for c in (g.get("burning") or []))
        safe_from = int(g.get("safe_rows_from", 11) or 11)

        alarm = obs.get("alarm") if isinstance(obs.get("alarm"), dict) else None
        door, door_open = set(), True
        if alarm:
            door = set(_t(c) for c in (alarm.get("door_cells") or []))
            door_open = bool(alarm.get("door_open", True))
        if not door_open:
            open_ -= door
        part = min(c[1] for c in door) if door else 5

        robot = obs.get("robot") or {}
        rob = _t(robot.get("cell", (0, 0)))
        health = float(obs.get("health", 100) or 0)

        gl = obs.get("glass") if isinstance(obs.get("glass"), dict) else None
        glass_on = gl is not None
        dmg = float(gl.get("damage", 0) or 0) if gl else 0.0

        flood = obs.get("flood")
        ffac = 1.3 if flood else 1.0

        people = obs.get("people") if isinstance(obs.get("people"), dict) else None
        pslow = float(people.get("slow", 2) or 2) if people else 1.0
        phelp = float(people.get("help_up_ticks", 0) or 0) if people else 0.0

        bag = obs.get("bag") or []
        bag_val = float(obs.get("bag_value") or 0)

        safe_all = [c for c in open_ if c[1] >= safe_from]
        dh, _ = self._search(safe_all, open_, burning, False)
        near_src = [c for c in open_ if c[1] > part]
        dn = None
        if alarm and door_open:
            dn, _ = self._search(near_src, open_, burning, False)

        # ---- timing
        ticks_left = float(obs.get("ticks_left", 500 - tick) or 0)
        t_cap = tick + ticks_left
        share = float(obs.get("burning_share") or 0)
        end_share = float(obs.get("end_share") or 0.5)
        self.hist.append((tick, share))
        t0, s0 = 0, 0.0
        for tt, ss in self.hist:
            if tt <= tick - 40:
                t0, s0 = tt, ss
        rate = max(0.0, (share - s0) / (tick - t0)) if tick > t0 else 0.0
        rem = max(0.0, end_share - share)
        t_fire = tick + rem / max(1.5 * rate, 0.0012)
        t_fire_r = tick + rem / max(rate, 0.0008)

        D, effect_end = None, False
        if alarm and door_open and not alarm.get("passed"):
            effect_end = alarm.get("effect") == "end"
            if alarm.get("on") and alarm.get("deadline") is not None:
                D = float(alarm.get("deadline"))
            else:
                D = max(float(alarm.get("earliest") or 0),
                        tick + float(alarm.get("warning") or 0) + 1)
        T_end = min(t_cap, t_fire)
        T_rel = min(t_cap, t_fire_r)
        if effect_end and D is not None:
            T_end = min(T_end, D)
            if alarm.get("on") and alarm.get("deadline") is not None:
                T_rel = min(T_rel, D)
            elif alarm.get("latest") is not None:
                T_rel = min(T_rel, float(alarm.get("latest")))

        hm = obs.get("home") or {}
        h_now = hm.get("ticks")
        if h_now is None:
            d = self._best(dh, [rob])
            if d is None:
                d0 = self._best(dh, [(rob[0] + 1, rob[1]), (rob[0] - 1, rob[1]),
                                     (rob[0], rob[1] + 1), (rob[0], rob[1] - 1)])
                if d0 is not None and obs.get("robot", {}).get("in_fire"):
                    d = (0, d0[1] + 1)
            # only trust our own estimate for planning, not for the plain "home" command
            h_plan = d[1] * self.tpc * ffac + self.drop_t if d is not None else None
        else:
            h_plan = float(h_now)

        def home_now_cmd():
            return self._home(obs, tick, h_now, glass_on, open_, burning, safe_all, rob)

        # ---- carrying a person: straight home
        if people and people.get("with_robot"):
            return home_now_cmd()

        # ---- low health with a load
        if bag and health < 35:
            return home_now_cmd()

        items = obs.get("items") or []

        def reach(cell):
            out = []
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    c = (cell[0] + a, cell[1] + b)
                    if c in open_:
                        out.append(c)
            return out

        def fire_dist(cell):
            if not burning:
                return 99
            return min(max(abs(cell[0] - b[0]), abs(cell[1] - b[1])) for b in burning)

        def candidates(relax):
            out = []
            for it in items:
                if it.get("where") != "floor":
                    continue
                k = it.get("id")
                if k in self.skip:
                    continue
                v = float(it.get("value") or 0)
                if v <= 0:
                    continue
                person = it.get("kind") == "person"
                if person and bag:
                    pass  # considered, but a bank comes first
                cell = _t(it["cell"])
                c = it.get("ticks_to_get")
                cmd = ("get", k)
                gcost = 0.0
                if c is None:
                    og = it.get("over_glass")
                    if glass_on and isinstance(og, dict) and og.get("cells_away") is not None:
                        c = float(og["cells_away"]) * self.tpc + self.pick_t
                        gcost = float(og.get("pieces", 0) or 0) * dmg
                        cmd = ("get", k, "glass")
                    else:
                        continue
                c = float(c)
                if person and phelp > self.pick_t:
                    c += phelp - self.pick_t
                if not self._ok(cmd, tick):
                    continue
                if gcost > 0 and gcost * 2 + 15 >= health:
                    continue
                rc = reach(cell)
                hs = self._best(dh, rc)
                if hs is None:
                    continue
                slow = pslow if person else 1.0
                h = hs[1] * self.tpc * ffac * slow + self.drop_t
                start = float(it.get("start") or v)
                lr = 0.0
                if it.get("burning"):
                    lr += self.iloss * start
                if it.get("in_water") and flood:
                    lr += float(flood.get("item_loss_per_tick", 0) or 0) * start
                if person and it.get("burning") and people:
                    lr = float(people.get("loss_per_tick_in_fire", 0) or 0) * start
                vp = v - lr * c
                if vp <= 0.05:
                    continue
                finish = tick + c + h
                margin = 8 + 0.12 * (c + h)
                far = cell[1] < part
                if relax:
                    if finish > T_rel - 3:
                        continue
                    slack = T_rel - finish
                else:
                    slack = T_end - finish - margin
                    if slack < 0:
                        continue
                    if D is not None and not effect_end and far and dn is not None:
                        e = self._best(dn, rc)
                        if e is None:
                            continue
                        if c + e[1] * self.tpc * ffac * slow + 4 > D - tick:
                            continue
                fd = fire_dist(cell)
                u = 1.0 + max(0, 4 - fd) / 4.0
                if D is not None and far:
                    u *= 1.3
                if person:
                    u *= 2.0
                base = h_plan if h_plan is not None else 0.0
                detour = max(c + h - base, 0.5 * c, 4.0)
                score = vp * u / (detour + 12.0)
                out.append({"id": k, "cmd": cmd, "vp": vp, "c": c, "h": h,
                            "slack": slack, "score": score, "person": person})
            out.sort(key=lambda x: -x["score"])
            return out

        cands = candidates(False)
        if bag:
            cands_ok = [x for x in cands if not x["person"]]
            pers = [x for x in cands if x["person"]]
            if pers and (not cands_ok or pers[0]["score"] > cands_ok[0]["score"]):
                return home_now_cmd()
            if not cands_ok:
                return home_now_cmd()
            best = cands_ok[0]
            p = min(0.5, max(0.0, (30.0 - best["slack"]) / 60.0))
            if best["vp"] < p * bag_val:
                return home_now_cmd()
            if h_now is not None:
                extra = float(h_now) + (best["h"] - self.drop_t + self.pick_t) - best["c"]
                if float(h_now) <= 25 and extra <= 12:
                    return home_now_cmd()
            return best["cmd"]

        # empty bag
        if cands:
            return cands[0]["cmd"]
        rel = candidates(True)
        if rel:
            return rel[0]["cmd"]

        # fire crossing, empty bag only
        dfr, _ = self._search([rob] + [n for n in reach(rob) if n == rob], open_, burning, True)
        if rob not in dfr:
            dfr, _ = self._search([rob], open_ | {rob}, burning, True)
        dfh, _ = self._search(safe_all, open_, burning, True)
        bestf, bsc = None, -1.0
        for it in items:
            if it.get("where") != "floor":
                continue
            k = it.get("id")
            if k in self.skip_fire:
                continue
            v = float(it.get("value") or 0)
            if v <= 0:
                continue
            cmd = ("get", k, True)
            if not self._ok(cmd, tick):
                continue
            rc = reach(_t(it["cell"]))
            a = self._best(dfr, rc)
            b = self._best(dfh, rc)
            if a is None or b is None:
                continue
            slow = pslow if it.get("kind") == "person" else 1.0
            fcells = a[0] + b[0] * slow
            hc = fcells * self.tpc * self.hloss * 1.4 + 6
            if hc >= health - 10:
                continue
            tt = a[1] * self.tpc + b[1] * self.tpc * slow + self.pick_t + self.drop_t
            if tick + tt > T_rel - 3:
                continue
            sc = v / (tt + 10.0 + hc)
            if sc > bsc:
                bestf, bsc = cmd, sc
        if bestf is not None:
            return bestf

        # nothing to do now: wait (out of the fire) while value remains, else stop
        left = any(it.get("where") == "floor" and float(it.get("value") or 0) > 0 for it in items)
        if not left or ticks_left <= 5:
            return None
        if robot.get("in_fire"):
            cool = [c for c in safe_all if c not in burning]
            if cool:
                tgt = min(cool, key=lambda c: (abs(c[0] - rob[0]) + abs(c[1] - rob[1]), c))
                cmd = ("go", (tgt[0], tgt[1]), True)
                if tgt != rob and self._ok(cmd, tick):
                    return cmd
        return ("wait", 10)
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/lockdown_w2/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.8065,
   "ticks": 374,
   "health": 100.0,
   "died": false,
   "decisions": 26,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00061,
   "slowest_decision": 0.00083,
   "commands": [
    "get 5",
    "get 4",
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
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 268,
   "health": 100.0,
   "died": false,
   "decisions": 15,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00066,
   "slowest_decision": 0.00093,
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
    "wait 10 [episode over]"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 1.0,
   "ticks": 288,
   "health": 100.0,
   "died": false,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00045,
   "slowest_decision": 0.00072,
   "commands": [
    "get 3",
    "get 6",
    "get 4",
    "get 7",
    "get 0",
    "get 2",
    "home",
    "get 1",
    "get 5",
    "home"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.6216,
   "ticks": 229,
   "health": 12.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.0006,
   "slowest_decision": 0.00094,
   "commands": [
    "get 6",
    "home",
    "get 3",
    "home",
    "get 5",
    "home",
    "get 2 [no route]",
    "get 2 True",
    "home True",
    "go (8, 12) True",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.7037,
   "ticks": 296,
   "health": 0.0,
   "died": true,
   "decisions": 21,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00063,
   "slowest_decision": 0.00102,
   "commands": [
    "get 6",
    "get 4",
    "get 7",
    "get 5",
    "get 1",
    "home",
    "get 3 [no route]",
    "get 0",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (8, 11) True",
    "wait 10",
    "go (7, 11) True",
    "wait 10",
    "go (6, 11) True",
    "wait 10",
    "go (2, 11) True",
    "wait 10"
   ]
  },
  "115": {
   "reflex": 0.5161,
   "score": 0.9355,
   "ticks": 295,
   "health": 0.0,
   "died": true,
   "decisions": 15,
   "illegal": 0,
   "raised": 0,
   "failed": 3,
   "seconds_per_decision": 0.00056,
   "slowest_decision": 0.00086,
   "commands": [
    "get 0",
    "get 4",
    "get 3",
    "get 1",
    "get 6",
    "get 2",
    "get 7 [no route]",
    "get 5",
    "home [no route]",
    "home True",
    "go (3, 11) True",
    "wait 10",
    "wait 10",
    "go (2, 11) True",
    "wait 10 [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.9167,
   "ticks": 354,
   "health": 0.0,
   "died": true,
   "decisions": 14,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00046,
   "slowest_decision": 0.00086,
   "commands": [
    "get 3",
    "home",
    "get 4",
    "home",
    "get 1",
    "home",
    "get 2",
    "home",
    "get 6",
    "get 5",
    "get 7",
    "home",
    "get 0 True",
    "home True [episode over]"
   ]
  },
  "117": {
   "reflex": 0.7083,
   "score": 0.7083,
   "ticks": 427,
   "health": 100.0,
   "died": false,
   "decisions": 37,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00065,
   "slowest_decision": 0.00075,
   "commands": [
    "get 6",
    "home",
    "get 1",
    "get 4",
    "home",
    "get 5",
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
  "118": {
   "reflex": 0.6818,
   "score": 0.8636,
   "ticks": 325,
   "health": 86.0,
   "died": false,
   "decisions": 21,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00057,
   "slowest_decision": 0.00078,
   "commands": [
    "get 6",
    "get 7",
    "get 2",
    "get 0",
    "get 5",
    "home",
    "get 1",
    "home",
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
    "wait 10"
   ]
  },
  "119": {
   "reflex": 0.2857,
   "score": 0.7857,
   "ticks": 281,
   "health": 28.0,
   "died": false,
   "decisions": 19,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 0.00056,
   "slowest_decision": 0.00078,
   "commands": [
    "get 0",
    "get 6",
    "get 1",
    "get 7 [no route]",
    "home True",
    "get 2",
    "home",
    "get 7 True",
    "home",
    "wait 10",
    "go (11, 11) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (11, 12) True",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.7992,
 "deaths": 3,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00057,
 "slowest_decision": 0.00102,
 "reflex_mean": 0.613,
 "gap_to_reflex": 0.1862,
 "gap_interval": [
  0.0899,
  0.2933
 ],
 "ahead_level_behind": [
  7,
  3,
  0
 ]
}

# The task

The program will play the lockdown task (sections 6 to 8 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.