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

## Room 100: final score 0.733, ended at tick 362 with health 100; 25 decisions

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
Chose: get item 1 (worth 2.0 now; about 26 ticks) (expected final score 0.725; letting the simple rule finish from here: 0.683)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 30.0.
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
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 5.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 31 ticks; 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 14 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 2.7 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 17 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 5
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 1.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 7 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 58 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 58 ticks

Decision 6
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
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
Time: tick 158; at most 342 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 6 at (2, 6): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 22 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 22 ticks

Decision 8
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 21 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 21 ticks

Decision 9
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 10
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 11
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 12
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 13
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 14
Time: tick 251; at most 249 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 15
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 16
Time: tick 271; at most 229 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 17
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 18
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 19
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 20
Time: tick 311; at most 189 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 21
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 22
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 23
Time: tick 341; at most 159 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 24
Time: tick 351; at most 149 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 25
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 50 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Flood: water spreads from a leak at (15, 2); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: episode over, 1 ticks

## Room 101: final score 0.969, ended at tick 323 with health 92; 9 decisions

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
Chose: get item 1 (worth 2.0 now; about 18 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.934)
Result: ok, 18 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 7.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 38 ticks) (expected final score 0.970; letting the simple rule finish from here: 0.969)
Result: ok, 38 ticks

Decision 4
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (0, 8): worth 8.0 (started at 8); no fire-free route to it
  item 4 at (5, 6): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.922; letting the simple rule finish from here: 0.000)
Result: ok, 50 ticks

Decision 5
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (6, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks) (expected final score 0.961; letting the simple rule finish from here: 0.883)
Result: ok, 30 ticks

Decision 6
Time: tick 184; at most 316 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (1, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.961; letting the simple rule finish from here: 0.961)
Result: ok, 10 ticks

Decision 7
Time: tick 194; at most 306 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (1, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 32.0.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.961)
Result: ok, 70 ticks

Decision 8
Time: tick 264; at most 236 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (14, 9), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 31.0, not banked yet. Banked so far: 0.0 of 32.0.
Flood: water spreads from a leak at (10, 8); 3 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 31.0; about 13 ticks) (expected final score 0.977; letting the simple rule finish from here: 0.977)
Result: ok, 13 ticks

Decision 9
Time: tick 277; at most 223 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (14, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 31.0 of 32.0.
Flood: water spreads from a leak at (10, 8); 5 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 74 ticks) (expected final score 0.969; letting the simple rule finish from here: 0.969)
Result: episode over, 46 ticks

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
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.760; letting the simple rule finish from here: 0.655)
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
Chose: get item 2 (worth 2.0 now; about 10 ticks) (expected final score 0.771; letting the simple rule finish from here: 0.771)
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
Chose: get item 7 (worth 1.0 now; about 10 ticks) (expected final score 0.826; letting the simple rule finish from here: 0.826)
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
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 11
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 12
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 13
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 14
Time: tick 251; at most 249 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 15
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 16
Time: tick 271; at most 229 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 17
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 18
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 19
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 20
Time: tick 311; at most 189 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 21
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 22
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 23
Time: tick 341; at most 159 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 24
Time: tick 351; at most 149 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

Decision 25
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Flood: water spreads from a leak at (11, 4); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 10 ticks

(11 later decisions not shown)

## Room 103: final score 0.297, ended at tick 235 with health 84; 7 decisions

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
You: cell (1, 1), health 84 of 100. At health 0 the episode ends and the bag is lost.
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
You: cell (1, 1), health 84 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 11.0 of 37.0.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 3.0 now; about 58 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: episode over, 40 ticks

## Room 104: final score 0.849, ended at tick 328 with health 100; 17 decisions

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
Chose: get item 2 (worth 3.0 now; about 26 ticks) (expected final score 0.844; letting the simple rule finish from here: 0.839)
Result: ok, 26 ticks

Decision 4
Time: tick 112; at most 388 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (3, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 5
Time: tick 146; at most 354 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 6
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 3.2 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 32 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 22 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.846)
Result: ok, 22 ticks

Decision 7
Time: tick 202; at most 298 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (8, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 1.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 10 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 30 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 30 ticks

Decision 8
Time: tick 232; at most 268 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 28.0; about 13 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 13 ticks

Decision 9
Time: tick 245; at most 255 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 10
Time: tick 255; at most 245 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 11
Time: tick 265; at most 235 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 12
Time: tick 275; at most 225 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 13
Time: tick 285; at most 215 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 14
Time: tick 295; at most 205 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 15
Time: tick 305; at most 195 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 16
Time: tick 315; at most 185 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 45 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 17
Time: tick 325; at most 175 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Flood: water spreads from a leak at (6, 5); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: episode over, 3 ticks

## Room 105: final score 0.581, ended at tick 247 with health 0; 7 decisions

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
You: cell (9, 8), health 98 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 25.0, not banked yet. Banked so far: 0.0 of 43.0.
Flood: water spreads from a leak at (5, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 25.0; about 17 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: ok, 17 ticks

Decision 6
Time: tick 155; at most 345 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (9, 11), health 98 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 25.0 of 43.0.
Flood: water spreads from a leak at (5, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 1, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: ok, 54 ticks

Decision 7
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (9, 2), health 66 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 25.0 of 43.0.
Flood: water spreads from a leak at (5, 3); 6 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected final score 0.721; letting the simple rule finish from here: 0.581)
Result: episode over, 38 ticks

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
Chose: go to the safe strip and bank the bag (worth 2.0; about 17 ticks) (expected final score 0.381; letting the simple rule finish from here: 0.381)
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

## Room 107: final score 1.000, ended at tick 424 with health 0; 26 decisions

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
Chose: get item 5 (worth 8.0 now; about 46 ticks) (expected final score 0.855; letting the simple rule finish from here: 0.855)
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
Chose: get item 7 (worth 1.0 now; about 50 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.892)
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
Chose: get item 4 (worth 5.0 now; about 14 ticks) (expected final score 0.947; letting the simple rule finish from here: 0.947)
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
Chose: get item 6 (worth 1.0 now; about 10 ticks) (expected final score 0.919; letting the simple rule finish from here: 0.919)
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
Chose: get item 1 (worth 1.0 now; about 50 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.934)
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
Items on the floor:
  item 2 at (11, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 26 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 26 ticks

Decision 9
Time: tick 242; at most 258 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 8 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 2 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 19.0; about 21 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 21 ticks

Decision 10
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 5 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 11
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 5 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 12
Time: tick 283; at most 217 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 5 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 13
Time: tick 293; at most 207 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 6 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 14
Time: tick 303; at most 197 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 15 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 15
Time: tick 313; at most 187 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 21 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 16
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 27 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 17
Time: tick 333; at most 167 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 29 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 18
Time: tick 343; at most 157 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 34 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 19
Time: tick 353; at most 147 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 39 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 20
Time: tick 363; at most 137 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 42 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 21
Time: tick 373; at most 127 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 44 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 22
Time: tick 383; at most 117 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (10, 11), health 82 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 48 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 23
Time: tick 393; at most 107 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (10, 11), health 62 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 57 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 24
Time: tick 403; at most 97 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (10, 11), health 42 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 59 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 25
Time: tick 413; at most 87 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (10, 11), health 22 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Flood: water spreads from a leak at (9, 3); 62 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

(1 later decisions not shown)

## Room 108: final score 0.624, ended at tick 500 with health 100; 14 decisions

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
Chose: get item 2 (worth 2.0 now; about 46 ticks) (expected final score 0.939; letting the simple rule finish from here: 0.924)
Result: ok, 46 ticks

Decision 3
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.5, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 4 (worth 1.0 now; about 50 ticks) (expected final score 0.927; letting the simple rule finish from here: 0.910)
Result: ok, 50 ticks

Decision 4
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.5, not banked yet. Banked so far: 0.0 of 33.0.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 66 ticks) (expected final score 0.955; letting the simple rule finish from here: 0.916)
Result: ok, 66 ticks

Decision 5
Time: tick 198; at most 302 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.5, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (14, 6); 10 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 1.0 (started at 2), IN WATER: loses 0.02 per tick; 12 cells away, about 64 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (12, 7): worth 7.8 (started at 8), IN WATER: loses 0.08 per tick; 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 7 (worth 7.8 now; about 46 ticks) (expected final score 0.635; letting the simple rule finish from here: 0.525)
Result: ok, 46 ticks

Decision 6
Time: tick 244; at most 256 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.6, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (14, 6); 18 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 3 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 4 cells away, about 28 ticks to walk there and pick it
  item 3 at (15, 8): worth 3.6 (started at 5), IN WATER: loses 0.05 per tick; 3 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 19 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 28 ticks) (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 29 ticks

Decision 7
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.6, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (14, 6); 30 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 7 cells away, about 52 ticks to walk there and pick it
  item 3 at (15, 8): worth 2.2 (started at 5), IN WATER: loses 0.05 per tick; 8 cells away, about 60 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 3 (worth 2.2 now; about 60 ticks) (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 106 ticks

Decision 8
Time: tick 379; at most 121 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 20.6, not banked yet. Banked so far: 0.0 of 33.0.
Flood: water spreads from a leak at (14, 6); 73 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 20.6; about 37 ticks) (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 65 ticks

Decision 9
Time: tick 444; at most 56 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 90 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 10 ticks

Decision 10
Time: tick 454; at most 46 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 94 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 10 ticks

Decision 11
Time: tick 464; at most 36 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 97 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 10 ticks

Decision 12
Time: tick 474; at most 26 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 100 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 10 ticks

Decision 13
Time: tick 484; at most 16 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 102 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: ok, 10 ticks

Decision 14
Time: tick 494; at most 6 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (14, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.6 of 33.0.
Flood: water spreads from a leak at (14, 6); 105 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire. You are WADING.
Items on the floor:
  item 0 at (14, 6): worth 0.0 (started at 2), IN WATER: loses 0.02 per tick; 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.624; letting the simple rule finish from here: 0.624)
Result: episode over, 6 ticks

## Room 109: final score 0.539, ended at tick 302 with health 14; 8 decisions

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
Chose: get item 3 (worth 2.0 now; about 46 ticks) (expected final score 0.606; letting the simple rule finish from here: 0.578)
Result: ok, 54 ticks

Decision 5
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 10), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.1, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (11, 10); 1 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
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
Flood: water spreads from a leak at (11, 10); 3 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 14 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 14 ticks

Decision 7
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (1, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.1, not banked yet. Banked so far: 0.0 of 28.0.
Flood: water spreads from a leak at (11, 10); 6 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.1; about 17 ticks) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: ok, 17 ticks

Decision 8
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (1, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.1 of 28.0.
Flood: water spreads from a leak at (11, 10); 13 cells are wet (~ on the map). Walking out of a wet cell takes 2 times as long; an item in water loses 1 % of its starting value per tick; wet floor does not catch fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: episode over, 81 ticks

# The previous round's program

```python
import heapq

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
INF = float("inf")


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.skip = set()        # fire-free gets that failed
        self.cross_skip = set()  # fire-crossing gets that failed
        self.hist = []           # (tick, burning share)
        self.prev = None         # (tick, burning set, fire distance map)
        self.sd = 0.0            # cells the fire front advanced (observed)
        self.st = 0.0            # ticks over which it was observed
        self.fails = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            return self._fallback(obs)

    # ------------------------------------------------------------------ fallback
    def _fallback(self, obs):
        try:
            if obs.get("bag"):
                h = obs.get("home") or {}
                if h.get("ticks") is not None:
                    return ("home",)
                return ("home", True)
            todo = [i for i in obs.get("items", [])
                    if i.get("where") == "floor" and i.get("value", 0) > 0
                    and i.get("cells_away") is not None and i.get("id") not in self.skip
                    and i.get("kind") != "person"]
            if todo:
                b = max(todo, key=lambda i: (i["value"], -i["cells_away"]))
                return ("get", b["id"])
            return ("wait", 10)
        except Exception:
            return ("wait", 10)

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            self.fails += 1
            if last[0] == "get" and len(last) >= 2:
                if len(last) == 2:
                    self.skip.add(last[1])
                else:
                    self.cross_skip.add(last[1])
        else:
            self.fails = 0
        if self.fails >= 8:
            return ("wait", 10)

        g = obs["grid"]
        safe_from = g["safe_rows_from"]
        burning = set(tuple(c) for c in g["burning"])
        walls = set(tuple(c) for c in g["walls"])
        openc = (set(tuple(c) for c in g["open"]) | burning) - walls
        rc = tuple(obs["robot"]["cell"])
        openc.add(rc)
        fl = obs.get("flood")
        wet = set(tuple(c) for c in fl.get("wet", [])) if fl else set()
        slow = (fl.get("slow") or 2) if fl else 1
        wloss = (fl.get("item_loss_per_tick") or 0.01) if fl else 0.0
        costs = obs["costs"]
        step = costs["ticks_per_cell"]
        pick = costs["pick_ticks"]
        drop = costs["drop_ticks"]
        iloss = costs["item_loss_per_tick"]
        health = obs["health"]
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value") or 0.0
        total = obs.get("total_value") or 1.0
        home = obs.get("home") or {}

        # bank immediately if standing in the safe strip with a load
        if bag and obs["robot"].get("in_safe"):
            return ("drop",)
        # loaded and no fire-free way home: it only gets worse, go now
        if bag and home.get("ticks") is None:
            return ("home", True)

        def mcost(c):
            return step * slow if c in wet else step

        # ---- fire distance (8-neighbour, wet never burns)
        dfire = {}
        q = []
        for c in burning:
            dfire[c] = 0
            q.append(c)
        qi = 0
        while qi < len(q):
            c = q[qi]
            qi += 1
            for dx, dy in N8:
                n = (c[0] + dx, c[1] + dy)
                if n in openc and n not in wet and n not in dfire:
                    dfire[n] = dfire[c] + 1
                    q.append(n)

        # ---- calibrate fire speed
        if self.prev is not None:
            pt, pb, pd = self.prev
            dt = tick - pt
            if dt >= 4:
                md = 0
                for c in burning - pb:
                    d = pd.get(c)
                    if d is not None and d > md:
                        md = d
                self.sd += md
                self.st += dt
        self.prev = (tick, burning, dfire)
        T = (0.85 * self.st + 42.0) / (self.sd + 3.0)
        T = max(5.0, min(25.0, T))

        fa = {}
        for c in openc:
            if c in burning:
                fa[c] = tick
            elif c in wet or c not in dfire:
                fa[c] = INF
            else:
                fa[c] = tick + T * dfire[c]

        # ---- deadline from tick cap and burning trend
        share = obs.get("burning_share", 0.0)
        endsh = obs.get("end_share", 0.5)
        self.hist.append((tick, share))
        rate = 0.0013
        old = [h for h in self.hist if tick - h[0] >= 40]
        if old:
            t0, s0 = old[-1]
            rate = max(rate, (share - s0) / max(1.0, tick - t0))
        if tick > 0:
            rate = max(rate, share / tick)
        share_ticks = max(0.0, endsh - share) / rate
        deadline = tick + min(obs.get("ticks_left", 500) - 2, 0.85 * share_ticks)

        passable = openc - burning

        def forward(start):
            dist = {start: 0.0}
            pq = [(0.0, start)]
            while pq:
                d, c = heapq.heappop(pq)
                if d > dist.get(c, INF):
                    continue
                w = mcost(c)
                for dx, dy in N4:
                    n = (c[0] + dx, c[1] + dy)
                    if n not in passable:
                        continue
                    nd = d + w
                    if nd < dist.get(n, INF):
                        dist[n] = nd
                        heapq.heappush(pq, (nd, n))
            return dist

        # distance to the safe strip (fire-free)
        H = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                H[c] = 0.0
                pq.append((0.0, c))
        heapq.heapify(pq)
        while pq:
            d, n = heapq.heappop(pq)
            if d > H.get(n, INF):
                continue
            for dx, dy in N4:
                c = (n[0] + dx, n[1] + dy)
                if c not in passable:
                    continue
                nd = d + mcost(c)
                if nd < H.get(c, INF):
                    H[c] = nd
                    heapq.heappush(pq, (nd, c))

        # latest time one may stand on a cell and still bank safely
        m = 6.0
        Lv = {}
        pq = []
        for c in passable:
            if c[1] >= safe_from:
                v = min(fa[c] - m, deadline) - drop
                Lv[c] = v
                pq.append((-v, c))
        heapq.heapify(pq)
        while pq:
            nv, n = heapq.heappop(pq)
            v = -nv
            if v < Lv.get(n, -INF):
                continue
            for dx, dy in N4:
                c = (n[0] + dx, n[1] + dy)
                if c not in passable:
                    continue
                cand_v = min(fa[c] - m, v - mcost(c))
                if cand_v > Lv.get(c, -INF):
                    Lv[c] = cand_v
                    heapq.heappush(pq, (-cand_v, c))

        def near(cell, pool):
            out = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    r = (cell[0] + dx, cell[1] + dy)
                    if r in pool:
                        out.append(r)
            return out

        def val_at(c, tp):
            v = c["value"]
            st = c["start"]
            if c["burning"]:
                v -= iloss * st * max(0.0, tp - tick)
            elif c["fa"] < tp:
                v -= iloss * st * (tp - c["fa"])
            if c["water"]:
                v -= wloss * st * max(0.0, tp - tick)
            return v

        Dr = forward(rc)
        floor = []
        for it in obs["items"]:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0.05:
                continue
            if it.get("kind") == "person":
                continue
            cell = tuple(it["cell"])
            floor.append(dict(id=it["id"], cell=cell, value=it["value"],
                              start=it.get("start", it["value"]),
                              burning=bool(it.get("burning")),
                              water=bool(it.get("in_water")),
                              fa=fa.get(cell, INF),
                              cells_away=it.get("cells_away"),
                              t1=it.get("ticks_to_get")))

        cand = []
        for c in floor:
            if c["cells_away"] is None or c["t1"] is None or c["id"] in self.skip:
                continue
            rs = near(c["cell"], passable)
            if not rs:
                continue
            c["p"] = min(rs, key=lambda r: (Dr.get(r, INF), r))
            cand.append(c)
        cand = sorted(cand, key=lambda c: -c["value"])[:9]
        Ds = [forward(c["p"]) for c in cand]

        # ---- tour search
        lam = total * 0.0002
        R = 40.0
        K = len(cand)
        if bag:
            base = bagv - lam * (home.get("ticks") or 0)
        else:
            base = 0.0
        best = {"score": base, "seq": []}
        budget = [12000]

        def rec(pos, t, used, vs, ms, seq):
            if budget[0] <= 0:
                return
            budget[0] -= 1
            if seq:
                ht = H.get(cand[pos]["p"], INF)
                if ht < INF:
                    tot = bagv + vs
                    tend = t + ht + drop
                    sc = tot - lam * (tend - tick) - tot * 0.3 * max(0.0, R - ms) / R
                    if sc > best["score"]:
                        best["score"] = sc
                        best["seq"] = list(seq)
            opts = []
            for k in range(K):
                if (used >> k) & 1:
                    continue
                c = cand[k]
                if pos < 0:
                    tr = c["t1"]
                else:
                    d = Ds[pos].get(c["p"], INF)
                    if d == INF:
                        continue
                    tr = d + pick
                tp = t + tr
                Lk = Lv.get(c["p"], -INF)
                if tp > Lk:
                    continue
                v = val_at(c, tp)
                if v <= 0.05:
                    continue
                opts.append((v / (tr + 1.0), v, k, tp, Lk - tp))
            if not opts:
                return
            rem = sum(o[1] for o in opts)
            if bagv + vs + rem <= best["score"]:
                return
            opts.sort(reverse=True)
            for _, v, k, tp, sl in opts:
                seq.append(cand[k]["id"])
                rec(k, tp, used | (1 << k), vs + v, min(ms, sl), seq)
                seq.pop()

        rec(-1, float(tick), 0, 0.0, INF, [])

        if best["seq"]:
            return ("get", best["seq"][0])
        if bag:
            return ("home",)

        # ---- bag empty: nothing safely reachable. Consider a crossing (nothing at stake).
        if not floor:
            return None

        def fforward(start):
            bestd = {start: (0.0, 0.0, 0.0)}
            pq2 = [(0.0, 0.0, 0.0, start)]
            while pq2:
                w, t, f, c = heapq.heappop(pq2)
                if w > bestd[c][0]:
                    continue
                mc = mcost(c)
                b = c in burning
                for dx, dy in N4:
                    n = (c[0] + dx, c[1] + dy)
                    if n not in openc:
                        continue
                    nw = w + mc * (3 if b else 1)
                    if n not in bestd or nw < bestd[n][0]:
                        bestd[n] = (nw, t + mc, f + (mc if b else 0.0))
                        heapq.heappush(pq2, (nw, t + mc, f + (mc if b else 0.0), n))
            return bestd

        def fto_safe():
            bestd = {}
            pq2 = []
            for c in openc:
                if c[1] >= safe_from:
                    f0 = float(drop) if c in burning else 0.0
                    bestd[c] = (f0 * 3, 0.0, f0)
                    pq2.append((f0 * 3, 0.0, f0, c))
            heapq.heapify(pq2)
            while pq2:
                w, t, f, n = heapq.heappop(pq2)
                if w > bestd[n][0]:
                    continue
                for dx, dy in N4:
                    c = (n[0] + dx, n[1] + dy)
                    if c not in openc:
                        continue
                    mc = mcost(c)
                    b = c in burning
                    nw = w + mc * (3 if b else 1)
                    if c not in bestd or nw < bestd[c][0]:
                        bestd[c] = (nw, t + mc, f + (mc if b else 0.0))
                        heapq.heappush(pq2, (nw, t + mc, f + (mc if b else 0.0), c))
            return bestd

        if health >= 50:
            Fr = fforward(rc)
            Fh = fto_safe()
            pick_best = None
            for c in floor:
                if c["id"] in self.cross_skip:
                    continue
                for r in near(c["cell"], openc):
                    go = Fr.get(r)
                    back = Fh.get(r)
                    if go is None or back is None:
                        continue
                    loss = 2.0 * (go[2] * 1.3 + back[2] * 1.7) + 8.0
                    if r in burning:
                        loss += 2.0 * pick
                    if health - loss < 30:
                        continue
                    ticks = go[1] + pick + back[1] + drop
                    if tick + ticks > deadline:
                        continue
                    v = val_at(c, tick + go[1] + pick)
                    if v <= 0.3:
                        continue
                    sc = v / (ticks + 1.0)
                    if pick_best is None or sc > pick_best[0]:
                        pick_best = (sc, c)
            if pick_best is not None:
                c = pick_best[1]
                if c["cells_away"] is not None and c["id"] not in self.skip:
                    return ("get", c["id"])
                return ("get", c["id"], True)

        # standing in fire with nothing to do: step off it
        if obs["robot"].get("in_fire"):
            Fr = fforward(rc)
            targets = [(v[0], c) for c, v in Fr.items() if c not in burning and c != rc]
            if targets:
                targets.sort()
                return ("go", targets[0][1], True)
        return ("wait", 10)
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/burst_w4/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.7097,
   "ticks": 383,
   "health": 0.0,
   "died": true,
   "decisions": 16,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.0016,
   "slowest_decision": 0.00394,
   "commands": [
    "get 5",
    "get 3",
    "get 7",
    "get 0",
    "home",
    "get 2 True",
    "home True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (6, 11) True",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 268,
   "health": 94.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00123,
   "slowest_decision": 0.00243,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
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
    "wait 10 [episode over]"
   ]
  },
  "112": {
   "reflex": 0.915,
   "score": 0.9286,
   "ticks": 195,
   "health": 100.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00183,
   "slowest_decision": 0.00289,
   "commands": [
    "get 4",
    "get 7",
    "get 3",
    "get 6",
    "get 2",
    "get 5",
    "get 1",
    "home",
    "wait 10"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.6216,
   "ticks": 236,
   "health": 100.0,
   "died": false,
   "decisions": 15,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00128,
   "slowest_decision": 0.00232,
   "commands": [
    "get 6",
    "get 2",
    "get 3",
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
    "wait 10 [episode over]"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.7037,
   "ticks": 300,
   "health": 80.0,
   "died": false,
   "decisions": 23,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00127,
   "slowest_decision": 0.00259,
   "commands": [
    "get 4",
    "get 6",
    "get 5",
    "get 7",
    "home",
    "get 0",
    "home",
    "get 1",
    "drop",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (0, 11) True",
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
   "reflex": 0.5161,
   "score": 0.6129,
   "ticks": 295,
   "health": 0.0,
   "died": true,
   "decisions": 10,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00137,
   "slowest_decision": 0.00277,
   "commands": [
    "get 0",
    "home",
    "get 4",
    "home",
    "get 1",
    "home True",
    "go (3, 11) True",
    "wait 10",
    "go (2, 11) True",
    "wait 10 [episode over]"
   ]
  },
  "116": {
   "reflex": 0.7222,
   "score": 0.8889,
   "ticks": 408,
   "health": 18.0,
   "died": false,
   "decisions": 18,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00102,
   "slowest_decision": 0.0025,
   "commands": [
    "get 3",
    "get 6",
    "get 5",
    "get 1",
    "get 4",
    "home",
    "wait 10",
    "get 7",
    "home True",
    "go (8, 9) True",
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
  "117": {
   "reflex": 0.8333,
   "score": 0.9583,
   "ticks": 282,
   "health": 98.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00185,
   "slowest_decision": 0.00341,
   "commands": [
    "get 6",
    "get 7",
    "get 0",
    "get 5",
    "get 4",
    "get 1",
    "home",
    "get 2",
    "home"
   ]
  },
  "118": {
   "reflex": 0.6818,
   "score": 0.4545,
   "ticks": 322,
   "health": 70.0,
   "died": false,
   "decisions": 17,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00136,
   "slowest_decision": 0.0023,
   "commands": [
    "get 0",
    "get 5",
    "get 4",
    "get 1",
    "home",
    "get 7 True",
    "home True",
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
   "score": 0.3929,
   "ticks": 282,
   "health": 16.0,
   "died": false,
   "decisions": 22,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00096,
   "slowest_decision": 0.00226,
   "commands": [
    "get 7",
    "get 2",
    "home",
    "get 0",
    "home True",
    "go (8, 12) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (10, 12) True",
    "wait 10",
    "go (11, 12) True",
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
 "mean": 0.6921,
 "deaths": 2,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00138,
 "slowest_decision": 0.00394,
 "reflex_mean": 0.6241,
 "gap_to_reflex": 0.068,
 "gap_interval": [
  -0.0168,
  0.1505
 ],
 "ahead_level_behind": [
  7,
  2,
  1
 ]
}

# The task

The program will play the burst task (sections 6 to 8 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.