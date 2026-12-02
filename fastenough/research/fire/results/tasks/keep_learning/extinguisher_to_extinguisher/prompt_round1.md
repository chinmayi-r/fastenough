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

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.733, ended at tick 361 with health 0; 21 decisions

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
Chose: get item 1 (worth 2.0 now; about 26 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.683)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 21 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 21 ticks

Decision 9
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (9, 9) and take it (6 cells, then 5 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 29 ticks

Decision 10
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (8, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: spray at cell (9, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 20 ticks

Decision 11
Time: tick 250; at most 250 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (8, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: spray at cell (8, 8): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 8 ticks

Decision 12
Time: tick 258; at most 242 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (8, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 1 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (8, 2): puts out the fire within 2 cell of it (8 ticks; 1 charge(s) left) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 20 ticks

Decision 13
Time: tick 278; at most 222 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 14
Time: tick 288; at most 212 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 15
Time: tick 298; at most 202 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 16
Time: tick 308; at most 192 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 17
Time: tick 318; at most 182 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (8, 4), health 86 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 18
Time: tick 328; at most 172 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (8, 4), health 66 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 19
Time: tick 338; at most 162 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (8, 4), health 46 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 20
Time: tick 348; at most 152 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (8, 4), health 26 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 10 ticks

Decision 21
Time: tick 358; at most 142 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (8, 4), health 6 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 30.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: wait 10 ticks (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: episode over, 3 ticks

## Room 101: final score 0.906, ended at tick 308 with health 76; 10 decisions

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
Chose: get item 7 (worth 5.0 now; about 50 ticks) (expected final score 0.962; letting the simple rule finish from here: 0.812)
Result: ok, 48 ticks

Decision 2
Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 46 ticks) (expected final score 1.000; letting the simple rule finish from here: 0.969)
Result: ok, 46 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 6.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 15 cells away, about 70 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 30 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: no route, 8 ticks

Decision 4
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 6.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (6, 4): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (0, 8): worth 8.0 (started at 8); no fire-free route to it
  item 4 at (5, 6): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (2, 7): worth 2.0 (started at 2); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 4, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.902; letting the simple rule finish from here: 0.000)
Result: ok, 42 ticks

Decision 5
Time: tick 144; at most 356 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (6, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 30 ticks) (expected final score 0.898; letting the simple rule finish from here: 0.839)
Result: ok, 30 ticks

Decision 6
Time: tick 174; at most 326 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (1, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 1.3 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 33 ticks; no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.898; letting the simple rule finish from here: 0.898)
Result: ok, 10 ticks

Decision 7
Time: tick 184; at most 316 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (1, 7), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 24.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.9 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 23 ticks; no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.906; letting the simple rule finish from here: 0.906)
Result: ok, 70 ticks

Decision 8
Time: tick 254; at most 246 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (14, 9), health 84 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 29.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 29.0; about 13 ticks) (expected final score 0.906; letting the simple rule finish from here: 0.906)
Result: ok, 13 ticks

Decision 9
Time: tick 267; at most 233 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (14, 11), health 84 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 29.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 74 ticks) (expected final score 0.906; letting the simple rule finish from here: 0.906)
Result: no route, 12 ticks

Decision 10
Time: tick 279; at most 221 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (11, 11), health 84 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 29.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.906; letting the simple rule finish from here: 0.906)
Result: episode over, 29 ticks

## Room 102: final score 0.828, ended at tick 230 with health 100; 60 decisions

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
Chose: get item 0 (worth 5.0 now; about 30 ticks) (expected final score 0.591; letting the simple rule finish from here: 0.578)
Result: ok, 28 ticks

Decision 2
Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 2.1 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 21 ticks; 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.784; letting the simple rule finish from here: 0.671)
Result: ok, 38 ticks

Decision 4
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 2 (worth 2.0 now; about 10 ticks) (expected final score 0.824; letting the simple rule finish from here: 0.772)
Result: ok, 10 ticks

Decision 5
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 24.0; about 21 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 21 ticks

Decision 9
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (10, 6) and take it (6 cells, then 5 ticks) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: ok, 29 ticks

Decision 10
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 11
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 12
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 13
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 14
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 15
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 16
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 17
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 18
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 19
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 20
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 21
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 22
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 23
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 24
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

Decision 25
Time: tick 230; at most 270 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 24.0 of 29.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (11, 4): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.828; letting the simple rule finish from here: 0.828)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 103: final score 0.297, ended at tick 235 with health 58; 7 decisions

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
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.149; letting the simple rule finish from here: 0.122)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 37.0.
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 3.0 now; about 58 ticks) (expected final score 0.297; letting the simple rule finish from here: 0.297)
Result: episode over, 40 ticks

## Room 104: final score 0.849, ended at tick 500 with health 100; 32 decisions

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
Chose: get item 0 (worth 2.0 now; about 46 ticks) (expected final score 0.844; letting the simple rule finish from here: 0.788)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 4
Time: tick 120; at most 380 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 7 (worth 5.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 5
Time: tick 154; at most 346 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 34 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 34 ticks

Decision 6
Time: tick 188; at most 312 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (3, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 2.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 24 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 22 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.846)
Result: ok, 22 ticks

Decision 7
Time: tick 210; at most 290 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 26.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.2 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 2 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 38 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 38 ticks

Decision 8
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (12, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 28.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 28.0; about 13 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 13 ticks

Decision 9
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (12, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (10, 9) and take it (2 cells, then 5 ticks) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 13 ticks

Decision 10
Time: tick 274; at most 226 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (11, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: spray at cell (9, 10): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: refused, 8 ticks

Decision 11
Time: tick 282; at most 218 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (11, 10), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: spray at cell (11, 7): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 12 ticks

Decision 12
Time: tick 294; at most 206 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (11, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 1 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: spray at cell (8, 7): puts out the fire within 2 cell of it (8 ticks; 1 charge(s) left) (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 12 ticks

Decision 13
Time: tick 306; at most 194 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 14
Time: tick 316; at most 184 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 15
Time: tick 326; at most 174 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 16
Time: tick 336; at most 164 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 31 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 17
Time: tick 346; at most 154 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 18
Time: tick 356; at most 144 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 19
Time: tick 366; at most 134 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 20
Time: tick 376; at most 124 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 21
Time: tick 386; at most 114 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 22
Time: tick 396; at most 104 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 23
Time: tick 406; at most 94 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 24
Time: tick 416; at most 84 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

Decision 25
Time: tick 426; at most 74 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (10, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 28.0 of 33.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.849; letting the simple rule finish from here: 0.849)
Result: ok, 10 ticks

(7 later decisions not shown)

## Room 105: final score 0.581, ended at tick 246 with health 0; 7 decisions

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
Chose: get item 2 (worth 8.0 now; about 26 ticks) (expected final score 0.477; letting the simple rule finish from here: 0.477)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 25.0; about 17 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: ok, 17 ticks

Decision 6
Time: tick 155; at most 345 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 25.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
You: cell (9, 2), health 64 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 25.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (8, 0): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected final score 0.721; letting the simple rule finish from here: 0.581)
Result: episode over, 37 ticks

## Room 106: final score 0.476, ended at tick 266 with health 28; 8 decisions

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
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.412)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 30 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.381)
Result: ok, 30 ticks

Decision 4
Time: tick 54; at most 446 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 10.0; about 21 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 21 ticks

Decision 5
Time: tick 75; at most 425 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 78 ticks

Decision 6
Time: tick 153; at most 347 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (12, 3), health 52 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 10.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 0 (worth 3.0 now; about 50 ticks) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 50 ticks

Decision 7
Time: tick 203; at most 297 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (4, 1), health 52 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 10.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: ok, 34 ticks

Decision 8
Time: tick 237; at most 263 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 42 % burns now.
You: cell (10, 1), health 44 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.0, not banked yet. Banked so far: 10.0 of 21.0.
Extinguisher: It lies at (7, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 7) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 6, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.476; letting the simple rule finish from here: 0.476)
Result: episode over, 29 ticks

## Room 107: final score 1.000, ended at tick 418 with health 0; 22 decisions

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
Chose: get item 5 (worth 8.0 now; about 46 ticks) (expected final score 0.855; letting the simple rule finish from here: 0.855)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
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
Chose: get item 7 (worth 1.0 now; about 50 ticks) (expected final score 0.974; letting the simple rule finish from here: 0.908)
Result: ok, 50 ticks

Decision 3
Time: tick 94; at most 406 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (14, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 10 ticks) (expected final score 0.961; letting the simple rule finish from here: 0.934)
Result: ok, 10 ticks

Decision 5
Time: tick 118; at most 382 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 50 ticks) (expected final score 0.997; letting the simple rule finish from here: 0.947)
Result: ok, 50 ticks

Decision 6
Time: tick 168; at most 332 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (3, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 26 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 26 ticks

Decision 7
Time: tick 194; at most 306 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 37 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 38 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 38 ticks

Decision 8
Time: tick 232; at most 268 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 9
Time: tick 242; at most 258 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 8 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 19.0; about 21 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 21 ticks

Decision 10
Time: tick 263; at most 237 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (10, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (8, 7) and take it (4 cells, then 5 ticks) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 21 ticks

Decision 11
Time: tick 284; at most 216 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: spray at cell (6, 8): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 12 ticks

Decision 12
Time: tick 296; at most 204 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (8, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: spray at cell (8, 11): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 12 ticks

Decision 13
Time: tick 308; at most 192 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (8, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 1 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: spray at cell (3, 9): puts out the fire within 2 cell of it (8 ticks; 1 charge(s) left) (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 20 ticks

Decision 14
Time: tick 328; at most 172 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (5, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 15
Time: tick 338; at most 162 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (5, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 16
Time: tick 348; at most 152 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 14 % burns now.
You: cell (5, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 17
Time: tick 358; at most 142 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (5, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 18
Time: tick 368; at most 132 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (5, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 19
Time: tick 378; at most 122 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (5, 9), health 80 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 20
Time: tick 388; at most 112 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (5, 9), health 60 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 21
Time: tick 398; at most 102 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (5, 9), health 40 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

Decision 22
Time: tick 408; at most 92 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (5, 9), health 20 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 19.0 of 19.0.
Extinguisher: You hold it; 0 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 1.000; letting the simple rule finish from here: 1.000)
Result: ok, 10 ticks

## Room 108: final score 0.987, ended at tick 339 with health 100; 60 decisions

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
Chose: get item 2 (worth 2.0 now; about 58 ticks) (expected final score 1.000; letting the simple rule finish from here: 0.939)
Result: ok, 56 ticks

Decision 2
Time: tick 56; at most 444 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 17 cells away, about 78 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 46 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 46 ticks

Decision 3
Time: tick 102; at most 398 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 4 (worth 1.0 now; about 14 ticks) (expected final score 0.972; letting the simple rule finish from here: 0.972)
Result: ok, 14 ticks

Decision 4
Time: tick 116; at most 384 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 7 (worth 8.0 now; about 50 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 50 ticks

Decision 5
Time: tick 166; at most 334 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 18.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 5.0 now; about 30 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 30 ticks

Decision 6
Time: tick 196; at most 304 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 23.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 38 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 38 ticks

Decision 7
Time: tick 234; at most 266 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (14, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 28.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 14 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 14 ticks

Decision 8
Time: tick 248; at most 252 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 30.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 2.0 now; about 62 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 62 ticks

Decision 9
Time: tick 310; at most 190 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 8 item(s) worth 32.6, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 32.6; about 13 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: ok, 13 ticks

Decision 10
Time: tick 323; at most 177 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: walk to the extinguisher at (9, 5) and take it (10 cells, then 5 ticks) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 16 ticks

Decision 11
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 12
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 13
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 14
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 15
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 16
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 17
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 18
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 19
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 20
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 21
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 22
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 23
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 24
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

Decision 25
Time: tick 339; at most 161 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 32.6 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: take the extinguisher, then spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected final score 0.987; letting the simple rule finish from here: 0.987)
Result: no route, 0 ticks

(35 later decisions not shown)

## Room 109: final score 0.539, ended at tick 276 with health 0; 8 decisions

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
Chose: get item 4 (worth 3.0 now; about 22 ticks) (expected final score 0.500; letting the simple rule finish from here: 0.179)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 54 ticks) (expected final score 0.536; letting the simple rule finish from here: 0.500)
Result: no route, 12 ticks

Decision 3
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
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
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 7, walking through fire (worth 8.0 now; no fire-free route, time unknown) (expected final score 0.539; letting the simple rule finish from here: 0.539)
Result: episode over, 55 ticks

# The previous round's program

```python
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _key(cmd):
    out = []
    for x in cmd:
        if isinstance(x, list):
            x = tuple(x)
        out.append(x)
    return tuple(out)


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        costs = self.rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4) or 4
        self.pick = costs.get("pick_ticks", 10) or 10
        self.drop = costs.get("drop_ticks", 5) or 5
        self.loss = costs.get("item_loss_per_tick", 0.02) or 0.02
        self.hloss = costs.get("health_loss_per_tick", 2.0) or 2.0
        self.banned = {}
        self.hist = []
        self.ests = [10.0]
        self.T = 9.0
        self.prevF = None
        self.prevB = None
        self.prev_tick = None
        self.last_tick = None
        self.same = 0

    # ------------------------------------------------------------------ helpers
    def is_banned(self, cmd, tick):
        return self.banned.get(_key(cmd), -1) >= tick

    def tbfs(self, start, t0, openc, F, safe_from, T, M):
        arr = {start: t0}
        safe_t = t0 if start[1] >= safe_from else None
        q = deque([start])
        while q:
            c = q.popleft()
            t = arr[c]
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in arr or n not in openc:
                    continue
                tn = t + self.tpc
                f = F.get(n)
                if f is not None and (f == 0 or tn > f * T - M):
                    continue
                arr[n] = tn
                if n[1] >= safe_from and (safe_t is None or tn < safe_t):
                    safe_t = tn
                q.append(n)
        return arr, safe_t

    def mf_path(self, start, is_target, openc, burning, P=10):
        dist = {start: 0}
        prev = {}
        h = [(0, start)]
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, INF):
                continue
            if is_target(c):
                path = [c]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                path.reverse()
                return path
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n not in openc:
                    continue
                nd = d + 1 + (P if n in burning else 0)
                if nd < dist.get(n, INF):
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(h, (nd, n))
        return None

    @staticmethod
    def aim_on(path, burning):
        if not path:
            return None
        for i in range(1, len(path)):
            if path[i] in burning:
                return path[min(i + 1, len(path) - 1)]
        return None

    def can_spray(self, obs, aim, tick):
        ext = obs.get("extinguisher")
        if not ext or aim is None:
            return False
        if (ext.get("charges") or 0) <= 0:
            return False
        if not ext.get("held"):
            ca = ext.get("cells_away")
            if ca is None or ca > 8:
                return False
        return not self.is_banned(("spray", tuple(aim)), tick)

    # ------------------------------------------------------------------ main
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.same < 3:
                    return ("home", True)
            except Exception:
                pass
            return None

    def _decide(self, obs):
        tick = obs["tick"]
        if tick == self.last_tick:
            self.same += 1
        else:
            self.same = 0
            self.last_tick = tick

        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            dur = 40 if last[0] in ("get", "spray", "take", "go") else 15
            self.banned[_key(last)] = tick + dur

        if self.same > 6:
            return ("wait", 5) if obs.get("ticks_left", 0) > 5 else None

        g = obs["grid"]
        safe_from = g.get("safe_rows_from", 11)
        burning = set(tuple(c) for c in g.get("burning", []))
        openc = set(tuple(c) for c in g.get("open", [])) | burning

        # fire distance map
        F = {}
        dq = deque()
        for c in burning:
            F[c] = 0
            dq.append(c)
        while dq:
            c = dq.popleft()
            for dx, dy in NB4:
                n = (c[0] + dx, c[1] + dy)
                if n in openc and n not in F and n[1] < safe_from:
                    F[n] = F[c] + 1
                    dq.append(n)

        # fire speed calibration
        if self.prevF is not None and self.prev_tick is not None and tick > self.prev_tick:
            newly = burning - self.prevB
            ds = [self.prevF.get(c) for c in newly]
            ds = [d for d in ds if d]
            if ds and tick - self.prev_tick >= 8:
                est = (tick - self.prev_tick) / float(max(ds))
                self.ests.append(est)
                self.ests = self.ests[-4:]
                self.T = max(4.0, min(15.0, 0.85 * sum(self.ests) / len(self.ests)))
        if self.prev_tick != tick:
            self.prevF, self.prevB, self.prev_tick = F, burning, tick
        T = self.T

        # deadline from time cap and burning share
        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.hist.append((tick, share))
        t_end = INF
        old = None
        for (t, s) in self.hist:
            if tick - 60 <= t < tick - 9:
                old = (t, s)
                break
        if old is not None and share > old[1]:
            rate = (share - old[1]) / float(tick - old[0])
            t_end = max(0.0, (end - share) / rate * 0.7)
        deadline = min(obs.get("ticks_left", 500), t_end) - 6

        robot = tuple(obs["robot"]["cell"])
        bag = obs.get("bag") or []
        bagv = obs.get("bag_value", 0.0) or 0.0
        health = obs.get("health", 100)
        items = [it for it in obs.get("items", [])
                 if it.get("where") == "floor" and it.get("kind", "item") != "person"]

        def reach_of(ic):
            return [(ic[0] + dx, ic[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if (ic[0] + dx, ic[1] + dy) in openc]

        M = 6.0
        arrR, hs0 = self.tbfs(robot, 0, openc, F, safe_from, T, M)
        H0 = hs0 + self.drop if hs0 is not None else None
        base = H0 if H0 is not None else 0

        # ---------- feasible, forecast-safe item
        best, bests = None, 0.0
        for it in items:
            if it.get("value", 0) <= 0.05 or it.get("ticks_to_get") is None:
                continue
            if self.is_banned(("get", it["id"]), tick):
                continue
            ic = tuple(it["cell"])
            cand = [(arrR[r], r) for r in reach_of(ic) if r in arrR]
            if not cand:
                continue
            tr, r = min(cand)
            tp = tr + self.pick
            st = it.get("start", it["value"])
            lp = self.loss * st
            v = it["value"]
            if it.get("burning"):
                v -= lp * tp
            else:
                f = F.get(ic)
                if f is not None and tp > f * T:
                    v -= lp * (tp - f * T) * 0.5
            if v < 0.1:
                continue
            Mh = 6.0 + 0.2 * (bagv + v)
            _, hs = self.tbfs(r, tp, openc, F, safe_from, T, Mh)
            if hs is None:
                continue
            th = hs + self.drop
            if th > deadline:
                continue
            extra = max(0.0, th - base)
            fr = [F[c] for c in reach_of(ic) if c in F]
            threat = min(fr) * T if fr else INF
            urg = 1.0 + (30.0 / (threat + 30.0) if threat < INF else 0.0)
            s = v / (extra + 12.0) * urg
            if s > bests:
                best, bests = it, s
        if best is not None:
            return ("get", best["id"])

        is_safe = lambda c: c[1] >= safe_from

        # ---------- bag in hand: bank it
        if bag:
            if obs.get("home") is not None and not self.is_banned(("home",), tick):
                return ("home",)
            path = self.mf_path(robot, is_safe, openc, burning)
            aim = self.aim_on(path, burning)
            if self.can_spray(obs, aim, tick):
                return ("spray", tuple(aim))
            if not self.is_banned(("home", True), tick):
                return ("home", True)
            return ("wait", 3) if obs.get("ticks_left", 0) > 3 else None

        # ---------- empty bag: reachable now (bold, nothing to lose but time)
        best, bests = None, 0.0
        for it in items:
            if it.get("value", 0) <= 0.1 or it.get("ticks_to_get") is None:
                continue
            if self.is_banned(("get", it["id"]), tick):
                continue
            ic = tuple(it["cell"])
            cand = [(arrR_s, r) for r in reach_of(ic)
                    for arrR_s in [None] if r in openc and r not in burning]
            _, hs = None, None
            hbest = None
            for _, r in cand:
                _, hs = self.tbfs(r, 0, openc, F, safe_from, 1e9, 0)
                if hs is not None and (hbest is None or hs < hbest):
                    hbest = hs
            if hbest is None:
                continue
            tot = it["ticks_to_get"] + hbest + self.drop
            if tot > deadline + 10:
                continue
            s = it["value"] / (tot + 12.0)
            if s > bests:
                best, bests = it, s
        if best is not None:
            return ("get", best["id"])

        # ---------- empty bag: items cut off by fire
        best, bests, binfo = None, 0.0, None
        for it in items:
            if it.get("value", 0) < 0.5:
                continue
            ic = tuple(it["cell"])
            rs = set(reach_of(ic))
            if not rs:
                continue
            pin = self.mf_path(robot, lambda c: c in rs, openc, burning)
            if pin is None:
                continue
            pout = self.mf_path(pin[-1], is_safe, openc, burning)
            if pout is None:
                continue
            nb_in = sum(1 for c in pin[1:] if c in burning)
            nb_out = sum(1 for c in pout[1:] if c in burning)
            ln = len(pin) + len(pout)
            if ln * self.tpc + self.pick + self.drop > deadline:
                continue
            s = it["value"] / (ln * self.tpc + 15.0 + 20.0 * (nb_in + nb_out))
            if s > bests:
                best, bests, binfo = it, s, (pin, nb_in, nb_out)
        if best is not None:
            pin, nb_in, nb_out = binfo
            aim = self.aim_on(pin, burning)
            if nb_in > 0 and self.can_spray(obs, aim, tick):
                return ("spray", tuple(aim))
            dmg = (nb_in + nb_out) * self.tpc * self.hloss
            if pin[-1] in burning:
                dmg += self.pick * self.hloss
            if health > 1.6 * dmg + 20 and not self.is_banned(("get", best["id"], True), tick):
                return ("get", best["id"], True)

        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/extinguisher/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.6452,
   "score": 0.7387,
   "ticks": 201,
   "health": 100.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00059,
   "slowest_decision": 0.00075,
   "commands": [
    "get 5",
    "get 3",
    "get 4",
    "get 7",
    "get 0",
    "home"
   ]
  },
  "111": {
   "reflex": 0.65,
   "score": 0.65,
   "ticks": 164,
   "health": 94.0,
   "died": false,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00068,
   "slowest_decision": 0.00154,
   "commands": [
    "get 6",
    "get 2",
    "get 7",
    "get 0",
    "home",
    "spray (7, 6) [no route]"
   ]
  },
  "112": {
   "reflex": 0.9286,
   "score": 0.9286,
   "ticks": 209,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00121,
   "slowest_decision": 0.00206,
   "commands": [
    "get 3",
    "get 4",
    "get 7",
    "get 6",
    "get 2",
    "get 5",
    "get 1",
    "home"
   ]
  },
  "113": {
   "reflex": 0.6216,
   "score": 0.4054,
   "ticks": 239,
   "health": 96.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 4,
   "seconds_per_decision": 0.00177,
   "slowest_decision": 0.00561,
   "commands": [
    "get 6",
    "get 3",
    "get 5",
    "home",
    "get 2 [no route]",
    "spray (8, 6) [refused]",
    "get 7",
    "home [no route]",
    "spray (8, 5) [episode over]"
   ]
  },
  "114": {
   "reflex": 0.3704,
   "score": 0.7037,
   "ticks": 188,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00085,
   "slowest_decision": 0.00191,
   "commands": [
    "get 6",
    "get 4",
    "get 7",
    "get 5",
    "home",
    "get 1",
    "get 0",
    "home"
   ]
  },
  "115": {
   "reflex": 0.5161,
   "score": 0.6129,
   "ticks": 300,
   "health": 100.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00205,
   "slowest_decision": 0.00755,
   "commands": [
    "get 0",
    "home",
    "get 4",
    "home",
    "get 1",
    "home [no route]",
    "spray (6, 7)",
    "home"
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
   "seconds_per_decision": 0.00168,
   "slowest_decision": 0.00444,
   "commands": [
    "get 3",
    "get 4",
    "get 1",
    "home",
    "get 6",
    "home",
    "get 5",
    "home"
   ]
  },
  "117": {
   "reflex": 0.8333,
   "score": 0.9875,
   "ticks": 296,
   "health": 92.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00127,
   "slowest_decision": 0.00247,
   "commands": [
    "get 6",
    "get 1",
    "get 4",
    "get 0",
    "get 7",
    "get 3",
    "get 5",
    "home",
    "get 2",
    "home [no route]",
    "home True"
   ]
  },
  "118": {
   "reflex": 0.6818,
   "score": 0.5,
   "ticks": 332,
   "health": 100.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00145,
   "slowest_decision": 0.0042,
   "commands": [
    "get 5",
    "get 0",
    "get 1",
    "get 4",
    "home",
    "spray (8, 2)",
    "get 7",
    "home",
    "get 2 [no route]",
    "spray (8, 3)",
    "get 2 True",
    "home"
   ]
  },
  "119": {
   "reflex": 0.2857,
   "score": 0.6786,
   "ticks": 307,
   "health": 50.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 3,
   "seconds_per_decision": 0.00157,
   "slowest_decision": 0.0065,
   "commands": [
    "get 7",
    "get 2",
    "home",
    "get 0",
    "home [no route]",
    "home True",
    "spray (8, 6)",
    "get 1",
    "home [no route]",
    "spray (8, 4)",
    "home",
    "spray (8, 6) [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.7011,
 "deaths": 0,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00131,
 "slowest_decision": 0.00755,
 "reflex_mean": 0.6255,
 "gap_to_reflex": 0.0756,
 "gap_interval": [
  -0.0332,
  0.1867
 ],
 "ahead_level_behind": [
  6,
  2,
  2
 ]
}

# Where the planner disagreed with the previous program (training rooms)

The previous program played these rooms. Before each of its commands the planner scored every command on the menu from that same state. Shown: the decisions where the planner's choice was expected to do better, the largest first. Fix the rules that led to these choices without breaking what worked.

## Room 100: your program scored 0.719; the planner disagreed at 5 of 10 decisions (expected loss there 0.090)

Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 8 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.5 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 3 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Your program chose: get item 6 (worth 2.0 now; about 50 ticks) (expected final score 0.716)
The planner would choose: get item 3 (worth 1.0 now; about 14 ticks) (expected 0.733)

Time: tick 128; at most 372 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (3, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 19.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 0 (worth 2.0 now; about 14 ticks) (expected final score 0.719)
The planner would choose: get item 3 (worth 1.0 now; about 46 ticks) (expected 0.733)

Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (6, 1): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 21.0; about 21 ticks) (expected final score 0.713)
The planner would choose: take the extinguisher, then spray at cell (9, 2): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.725)

Time: tick 163; at most 337 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (2, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 21.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (6, 1): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Your program chose: get item 3 (worth 1.0 now; about 66 ticks) (expected final score 0.700)
The planner would choose: take the extinguisher, then spray at cell (9, 3): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.727)

Time: tick 233; at most 267 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (6, 2), health 78 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 0.6, not banked yet. Banked so far: 21.0 of 30.0.
Extinguisher: It lies at (9, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (12, 2) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.700)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 0.6; no fire-free route, time unknown) (expected 0.719)

## Room 101: your program scored 0.750; the planner disagreed at 5 of 6 decisions (expected loss there 0.524)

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
Your program chose: get item 4 (worth 8.0 now; about 22 ticks) (expected final score 0.812)
The planner would choose: get item 7 (worth 5.0 now; about 50 ticks) (expected 0.962)

Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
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
Your program chose: get item 2 (worth 8.0 now; about 30 ticks) (expected final score 0.812)
The planner would choose: get item 7 (worth 5.0 now; about 46 ticks) (expected 0.969)

Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.764)
The planner would choose: get item 1 (worth 2.0 now; about 42 ticks) (expected 0.812)

Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 5 (worth 5.0 now; about 70 ticks) (expected final score 0.855)
The planner would choose: get item 7 (worth 5.0 now; about 66 ticks) (expected 0.969)

Time: tick 130; at most 370 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (14, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 23.0, not banked yet. Banked so far: 0.0 of 32.0.
Extinguisher: It lies at (8, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (5, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Your program chose: get item 0 (worth 1.0 now; about 66 ticks) (expected final score 0.750)
The planner would choose: take the extinguisher, then spray at cell (8, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.805)

## Room 102: your program scored 0.532; the planner disagreed at 6 of 8 decisions (expected loss there 0.873)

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
Your program chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.579)
The planner would choose: get item 0 (worth 5.0 now; about 30 ticks) (expected 0.591)

Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 4 (worth 3.0 now; about 26 ticks) (expected final score 0.396)
The planner would choose: get item 1 (worth 5.0 now; about 38 ticks) (expected 0.640)

Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 1): worth 3.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 37 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 7 (worth 1.0 now; about 26 ticks) (expected final score 0.473)
The planner would choose: take the extinguisher, then spray at cell (8, 1): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.567)

Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.1 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 11 ticks; 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 9.0; about 21 ticks) (expected final score 0.397)
The planner would choose: take the extinguisher, then spray at cell (7, 2): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.612)

Time: tick 85; at most 415 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 9.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Your program chose: get item 0 (worth 5.0 now; about 46 ticks) (expected final score 0.398)
The planner would choose: take the extinguisher, then spray at cell (7, 2): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.483)

Time: tick 145; at most 355 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 6.4, not banked yet. Banked so far: 9.0 of 29.0.
Extinguisher: It lies at (10, 6) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (7, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.310)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 6.4; no fire-free route, time unknown) (expected 0.532)

## Room 103: your program scored 0.432; the planner disagreed at 3 of 5 decisions (expected loss there 0.284)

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
Your program chose: get item 0 (worth 8.0 now; about 30 ticks) (expected final score 0.122)
The planner would choose: get item 6 (worth 3.0 now; about 38 ticks) (expected 0.149)

Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (8, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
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
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 8.0; about 45 ticks) (expected final score 0.216)
The planner would choose: walk to the extinguisher at (10, 7) and take it (17 cells, then 5 ticks) (expected 0.257)

Time: tick 159; at most 341 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (1, 3), health 90 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 8.0 of 37.0.
Extinguisher: It lies at (10, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.216)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected 0.432)

## Room 104: your program scored 0.849; the planner disagreed at 6 of 10 decisions (expected loss there 0.344)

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
Your program chose: get item 4 (worth 8.0 now; about 22 ticks) (expected final score 0.788)
The planner would choose: get item 0 (worth 2.0 now; about 46 ticks) (expected 0.844)

Time: tick 38; at most 462 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Your program chose: get item 6 (worth 3.0 now; about 18 ticks) (expected final score 0.788)
The planner would choose: get item 0 (worth 2.0 now; about 34 ticks) (expected 0.849)

Time: tick 56; at most 444 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (7, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 14 cells away, about 66 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Your program chose: get item 1 (worth 5.0 now; about 26 ticks) (expected final score 0.773)
The planner would choose: get item 0 (worth 2.0 now; about 42 ticks) (expected 0.849)

Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (11, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 21.0, not banked yet. Banked so far: 0.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Your program chose: get item 5 (worth 2.0 now; about 18 ticks) (expected final score 0.788)
The planner would choose: get item 0 (worth 2.0 now; about 58 ticks) (expected 0.849)

Time: tick 159; at most 341 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 26.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Your program chose: get item 0 (worth 2.0 now; about 70 ticks) (expected final score 0.788)
The planner would choose: take the extinguisher, then spray at cell (8, 5): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.818)

Time: tick 229; at most 271 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (4, 3), health 96 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 26.0 of 33.0.
Extinguisher: It lies at (10, 9) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (11, 1) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.788)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 2.0; no fire-free route, time unknown) (expected 0.849)

## Room 105: your program scored 0.744; the planner disagreed at 8 of 14 decisions (expected loss there 0.977)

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
Your program chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.279)
The planner would choose: get item 2 (worth 8.0 now; about 26 ticks) (expected 0.477)

Time: tick 14; at most 486 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Your program chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks) (expected final score 0.424)
The planner would choose: get item 1 (worth 8.0 now; about 42 ticks) (expected 0.628)

Time: tick 31; at most 469 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 16 cells away, about 74 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Your program chose: get item 2 (worth 8.0 now; about 42 ticks) (expected final score 0.424)
The planner would choose: get item 1 (worth 8.0 now; about 54 ticks) (expected 0.581)

Time: tick 73; at most 427 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 8.0 of 43.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 8.0; about 33 ticks) (expected final score 0.372)
The planner would choose: take the extinguisher, then spray at cell (6, 6): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.424)

Time: tick 139; at most 361 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (8, 6), health 88 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 43.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Your program chose: get item 7 (worth 8.0 now; about 38 ticks) (expected final score 0.512)
The planner would choose: spray at cell (5, 6): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected 0.581)

Time: tick 177; at most 323 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (5, 2), health 88 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 16.0 of 43.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 8.0; about 53 ticks) (expected final score 0.419)
The planner would choose: spray at cell (6, 5): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected 0.558)

Time: tick 205; at most 295 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (8, 6), health 82 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 16.0 of 43.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('spray', (8, 8)) (expected final score 0.558)
The planner would choose: spray at cell (8, 7): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected 0.611)

Time: tick 213; at most 287 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 16 % burns now.
You: cell (8, 6), health 68 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 16.0 of 43.0.
Extinguisher: You hold it; 1 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (4, 6) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 25 ticks to walk there and bank
Your program chose: ('home', True) (expected final score 0.558)
The planner would choose: spray at cell (7, 5): puts out the fire within 2 cell of it (8 ticks; 1 charge(s) left) (expected 0.663)

## Room 106: your program scored 0.476; the planner disagreed at 2 of 8 decisions (expected loss there 0.209)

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
Your program chose: get item 4 (worth 8.0 now; about 26 ticks) (expected final score 0.325)
The planner would choose: get item 1 (worth 1.0 now; about 10 ticks) (expected 0.476)

Time: tick 28; at most 472 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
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
Your program chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks) (expected final score 0.416)
The planner would choose: get item 1 (worth 1.0 now; about 22 ticks) (expected 0.474)

## Room 107: your program scored 1.000; the planner disagreed at 6 of 10 decisions (expected loss there 0.461)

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
Your program chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.658)
The planner would choose: get item 5 (worth 8.0 now; about 46 ticks) (expected 0.855)

Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 2 (worth 1.0 now; about 14 ticks) (expected final score 0.842)
The planner would choose: get item 6 (worth 1.0 now; about 46 ticks) (expected 0.934)

Time: tick 26; at most 474 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Your program chose: get item 0 (worth 1.0 now; about 26 ticks) (expected final score 0.803)
The planner would choose: get item 5 (worth 8.0 now; about 50 ticks) (expected 0.855)

Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Your program chose: get item 4 (worth 5.0 now; about 38 ticks) (expected final score 0.921)
The planner would choose: get item 7 (worth 1.0 now; about 50 ticks) (expected 0.961)

Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Your program chose: get item 6 (worth 1.0 now; about 14 ticks) (expected final score 0.921)
The planner would choose: get item 7 (worth 1.0 now; about 22 ticks) (expected 0.961)

Time: tick 156; at most 344 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (14, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 19.0.
Extinguisher: It lies at (8, 7) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (1, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 18.0; about 61 ticks) (expected final score 0.961)
The planner would choose: get item 1 (worth 1.0 now; about 54 ticks) (expected 1.000)

## Room 108: your program scored 0.939; the planner disagreed at 3 of 10 decisions (expected loss there 0.151)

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
Your program chose: get item 7 (worth 8.0 now; about 18 ticks) (expected final score 0.939)
The planner would choose: get item 2 (worth 2.0 now; about 58 ticks) (expected 1.000)

Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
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
Your program chose: get item 3 (worth 5.0 now; about 22 ticks) (expected final score 0.939)
The planner would choose: get item 2 (worth 2.0 now; about 66 ticks) (expected 1.000)

Time: tick 325; at most 175 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 30.0 of 33.0.
Extinguisher: It lies at (9, 5) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (0, 0) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.909)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 1.0; no fire-free route, time unknown) (expected 0.939)

## Room 109: your program scored 0.433; the planner disagreed at 6 of 11 decisions (expected loss there 0.693)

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
Your program chose: get item 5 (worth 5.0 now; about 50 ticks) (expected final score 0.464)
The planner would choose: get item 4 (worth 3.0 now; about 22 ticks) (expected 0.500)

Time: tick 48; at most 452 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (1, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Your program chose: get item 6 (worth 5.0 now; about 10 ticks) (expected final score 0.478)
The planner would choose: get item 3 (worth 2.0 now; about 42 ticks) (expected 0.500)

Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (1, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 28.0.
Extinguisher: It lies at (10, 8) (X on the map); 3 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Your program chose: go to the safe strip and bank the bag (worth 12.0; about 17 ticks) (expected final score 0.493)
The planner would choose: take the extinguisher, then spray at cell (7, 8): puts out the fire within 2 cell of it (8 ticks; 3 charge(s) left) (expected 0.513)

Time: tick 173; at most 327 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (11, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.1 of 28.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 17 cells away, about 78 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 15 cells away, about 70 ticks to walk there and pick it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Your program chose: get item 7 (worth 8.0 now; about 70 ticks) (expected final score 0.433)
The planner would choose: spray at cell (10, 10): puts out the fire within 2 cell of it (8 ticks; 2 charge(s) left) (expected 0.477)

Time: tick 243; at most 257 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (2, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 12.1 of 28.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('home',) (expected final score 0.433)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected 0.719)

Time: tick 243; at most 257 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (2, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 12.1 of 28.0.
Extinguisher: You hold it; 2 charge(s). A spray, aimed at a cell up to 2 cells away, puts out the fire within 2 cell of it, in 8 ticks. The fire's source at (8, 8) never goes out, and floor put out can catch fire again: a spray buys time, it cannot end the fire.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Your program chose: ('spray', (8, 7)) (expected final score 0.433)
The planner would choose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown) (expected 0.719)

# The task

The program will play the extinguisher task (sections 6 to 8 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.