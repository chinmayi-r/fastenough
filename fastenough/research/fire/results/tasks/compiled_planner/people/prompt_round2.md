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
Bag: empty. Banked so far: 0.0 of 42.0.
Costs: walking 4 ticks per cell, a pick 10 ticks, banking 5 ticks. An item on a burning cell loses 2 % of its starting value per tick. In fire you lose 2 health per tick.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.

Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); 12 cells away, about 68 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank

What you did so far:
  nothing yet

Map (the number on the left is the row; the top row is row 14, columns run 0 to 15 left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item, P a person):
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
 1 ....2.3........P
 0 .............7..

Options:
A. get item 8 (worth 12.0 now; about 68 ticks)
B. get item 5 (worth 8.0 now; about 42 ticks)
C. get item 7 (worth 8.0 now; about 54 ticks)
D. get item 2 (worth 5.0 now; about 46 ticks)
E. get item 0 (worth 2.0 now; about 38 ticks)
F. get item 1 (worth 2.0 now; about 26 ticks)
G. get item 4 (worth 2.0 now; about 14 ticks)
H. get item 6 (worth 2.0 now; about 34 ticks)
I. get item 3 (worth 1.0 now; about 38 ticks)
J. wait 10 ticks

# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.524, ended at tick 362 with health 100; 25 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); 12 cells away, about 68 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 26 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.488)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (7, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 5 at (4, 2): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (13, 0): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); 10 cells away, about 60 ticks to walk there and pick it
Safe strip (rows 11 and above): 6 cells away, about 29 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 26 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 26 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 5.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 31 ticks; 13 cells away, about 62 ticks to walk there and pick it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); 11 cells away, about 64 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 14 ticks

Decision 4
Time: tick 64; at most 436 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 15.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 2.7 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 17 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 3 (worth 1.0 now; about 10 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 5
Time: tick 74; at most 426 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 1.1 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 7 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 2.0 now; about 58 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 58 ticks

Decision 6
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (2, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 18.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 4 at (7, 8): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 26 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 26 ticks

Decision 7
Time: tick 158; at most 342 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 6 item(s) worth 20.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 6 at (2, 6): worth 2.0 (started at 2); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 22 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 22 ticks

Decision 8
Time: tick 180; at most 320 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 7 item(s) worth 22.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 22.0; about 21 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 21 ticks

Decision 9
Time: tick 201; at most 299 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 10
Time: tick 211; at most 289 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 20 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 11
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 12
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 22 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 13
Time: tick 241; at most 259 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 26 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 14
Time: tick 251; at most 249 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 15
Time: tick 261; at most 239 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 16
Time: tick 271; at most 229 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 17
Time: tick 281; at most 219 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 30 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 18
Time: tick 291; at most 209 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 19
Time: tick 301; at most 199 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 20
Time: tick 311; at most 189 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 21
Time: tick 321; at most 179 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 38 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 22
Time: tick 331; at most 169 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 41 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 23
Time: tick 341; at most 159 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 24
Time: tick 351; at most 149 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 10 ticks

Decision 25
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 50 % burns now.
You: cell (3, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 22.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: episode over, 1 ticks

## Room 101: final score 0.682, ended at tick 308 with health 100; 8 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  PERSON 8 at (10, 4): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 44 ticks) (expected final score 0.733; letting the simple rule finish from here: 0.733)
Result: ok, 42 ticks

Decision 2
Time: tick 42; at most 458 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 12 cells away, about 106 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 2 cells away, about 26 ticks to walk there and pick it
  item 2 at (0, 8): worth 8.0 (started at 8); 12 cells away, about 106 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
  item 4 at (5, 6): worth 8.0 (started at 8); 7 cells away, about 66 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 114 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 12.0; about 77 ticks) (expected final score 0.780; letting the simple rule finish from here: 0.780)
Result: ok, 140 ticks

Decision 3
Time: tick 182; at most 318 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 21 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (6, 4): worth 1.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 25 ticks; no fire-free route to it
  item 2 at (0, 8): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (5, 6): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (2, 4): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 34 ticks) (expected final score 0.573; letting the simple rule finish from here: 0.573)
Result: ok, 38 ticks

Decision 4
Time: tick 220; at most 280 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (5, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 12.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (0, 8): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (2, 4): worth 2.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 20 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 26 ticks) (expected final score 0.489; letting the simple rule finish from here: 0.489)
Result: ok, 26 ticks

Decision 5
Time: tick 246; at most 254 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 37 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 16.0, not banked yet. Banked so far: 12.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 2.0 now; about 10 ticks) (expected final score 0.705; letting the simple rule finish from here: 0.705)
Result: ok, 10 ticks

Decision 6
Time: tick 256; at most 244 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (1, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 18.0, not banked yet. Banked so far: 12.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 18.0; about 21 ticks) (expected final score 0.682; letting the simple rule finish from here: 0.597)
Result: ok, 21 ticks

Decision 7
Time: tick 277; at most 223 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (1, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 30.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 22 ticks) (expected final score 0.688; letting the simple rule finish from here: 0.682)
Result: ok, 22 ticks

Decision 8
Time: tick 299; at most 201 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 30.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 3): worth 0.9 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 44 ticks; no fire-free route to it
  item 5 at (15, 10): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 1.0; about 17 ticks) (expected final score 0.688; letting the simple rule finish from here: 0.688)
Result: episode over, 9 ticks

## Room 102: final score 0.512, ended at tick 347 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (6, 1): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  PERSON 8 at (11, 3): worth 12.0 (started at 12); 7 cells away, about 48 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 48 ticks) (expected final score 0.468; letting the simple rule finish from here: 0.468)
Result: ok, 46 ticks

Decision 2
Time: tick 46; at most 454 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 1): worth 2.9 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 29 ticks; 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 85 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 18 ticks) (expected final score 0.433; letting the simple rule finish from here: 0.433)
Result: refused, 15 ticks

Decision 3
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.506; letting the simple rule finish from here: 0.506)
Result: refused, 0 ticks

Decision 4
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.355; letting the simple rule finish from here: 0.355)
Result: refused, 0 ticks

Decision 5
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.511; letting the simple rule finish from here: 0.511)
Result: refused, 0 ticks

Decision 6
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.511; letting the simple rule finish from here: 0.511)
Result: refused, 0 ticks

Decision 7
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.508; letting the simple rule finish from here: 0.508)
Result: refused, 0 ticks

Decision 8
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.493; letting the simple rule finish from here: 0.493)
Result: refused, 0 ticks

Decision 9
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.454; letting the simple rule finish from here: 0.454)
Result: refused, 0 ticks

Decision 10
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.450; letting the simple rule finish from here: 0.450)
Result: refused, 0 ticks

Decision 11
Time: tick 61; at most 439 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 1.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 14 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.449; letting the simple rule finish from here: 0.442)
Result: ok, 10 ticks

Decision 12
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.461; letting the simple rule finish from here: 0.461)
Result: refused, 0 ticks

Decision 13
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.464; letting the simple rule finish from here: 0.464)
Result: refused, 0 ticks

Decision 14
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.512; letting the simple rule finish from here: 0.512)
Result: refused, 0 ticks

Decision 15
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.453; letting the simple rule finish from here: 0.453)
Result: refused, 0 ticks

Decision 16
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.503; letting the simple rule finish from here: 0.503)
Result: refused, 0 ticks

Decision 17
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.504; letting the simple rule finish from here: 0.504)
Result: refused, 0 ticks

Decision 18
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.430; letting the simple rule finish from here: 0.430)
Result: refused, 0 ticks

Decision 19
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.477; letting the simple rule finish from here: 0.477)
Result: refused, 0 ticks

Decision 20
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.488; letting the simple rule finish from here: 0.488)
Result: refused, 0 ticks

Decision 21
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.486; letting the simple rule finish from here: 0.486)
Result: refused, 0 ticks

Decision 22
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.355; letting the simple rule finish from here: 0.355)
Result: refused, 0 ticks

Decision 23
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.504; letting the simple rule finish from here: 0.504)
Result: refused, 0 ticks

Decision 24
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.448; letting the simple rule finish from here: 0.448)
Result: refused, 0 ticks

Decision 25
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.4 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 4 ticks; 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 4 cells away, about 42 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 0 (worth 5.0 now; about 10 ticks) (expected final score 0.487; letting the simple rule finish from here: 0.487)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 103: final score 0.225, ended at tick 228 with health 58; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 11 cells away, about 64 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 38 ticks) (expected final score 0.112; letting the simple rule finish from here: 0.092)
Result: ok, 36 ticks

Decision 2
Time: tick 36; at most 464 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (6, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (14, 1): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 4 cells away, about 36 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 14 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: ok, 14 ticks

Decision 3
Time: tick 50; at most 450 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 5 cells away, about 40 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 11.0; about 45 ticks) (expected final score 0.168; letting the simple rule finish from here: 0.168)
Result: ok, 49 ticks

Decision 4
Time: tick 99; at most 401 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 17 % burns now.
You: cell (4, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 19 cells away, about 86 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 18 cells away, about 82 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 17 cells away, about 78 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 17 cells away, about 78 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 16 cells away, about 84 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 84 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: no route, 8 ticks

Decision 5
Time: tick 107; at most 393 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (4, 9), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); no fire-free route to it
  item 2 at (0, 0): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (13, 0): worth 3.0 (started at 3); no fire-free route to it
  item 4 at (0, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (11, 3): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (0, 2): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: ok, 76 ticks

Decision 6
Time: tick 183; at most 317 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 40 % burns now.
You: cell (3, 2), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 10 cells away, about 90 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 3 cells away, about 34 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 7 cells away, about 66 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 34 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 45 ticks

Decision 7
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 8
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 9
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 10
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 11
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 12
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 13
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 14
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 15
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 16
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 17
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 18
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 19
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 20
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 21
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 22
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 23
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 24
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

Decision 25
Time: tick 228; at most 272 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (1, 1), health 58 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 11.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 2 (worth 8.0 now; about 10 ticks) (expected final score 0.225; letting the simple rule finish from here: 0.225)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 104: final score 0.578, ended at tick 326 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  PERSON 8 at (6, 2): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 44 ticks) (expected final score 0.783; letting the simple rule finish from here: 0.783)
Result: ok, 42 ticks

Decision 2
Time: tick 42; at most 458 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 9 cells away, about 82 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 82 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); 7 cells away, about 66 ticks to walk there and pick it
  item 4 at (5, 7): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 11 cells away, about 98 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 5 cells away, about 50 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 69 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 50 ticks) (expected final score 0.800; letting the simple rule finish from here: 0.800)
Result: refused, 75 ticks

Decision 3
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.711; letting the simple rule finish from here: 0.711)
Result: refused, 0 ticks

Decision 4
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.771; letting the simple rule finish from here: 0.771)
Result: refused, 0 ticks

Decision 5
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.617; letting the simple rule finish from here: 0.617)
Result: refused, 0 ticks

Decision 6
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.700; letting the simple rule finish from here: 0.700)
Result: refused, 0 ticks

Decision 7
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.782; letting the simple rule finish from here: 0.782)
Result: refused, 0 ticks

Decision 8
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.677; letting the simple rule finish from here: 0.677)
Result: refused, 0 ticks

Decision 9
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.745; letting the simple rule finish from here: 0.745)
Result: refused, 0 ticks

Decision 10
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.750; letting the simple rule finish from here: 0.750)
Result: refused, 0 ticks

Decision 11
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.723; letting the simple rule finish from here: 0.723)
Result: refused, 0 ticks

Decision 12
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.756; letting the simple rule finish from here: 0.756)
Result: refused, 0 ticks

Decision 13
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.731; letting the simple rule finish from here: 0.731)
Result: refused, 0 ticks

Decision 14
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.694; letting the simple rule finish from here: 0.694)
Result: refused, 0 ticks

Decision 15
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.784; letting the simple rule finish from here: 0.784)
Result: refused, 0 ticks

Decision 16
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.656; letting the simple rule finish from here: 0.656)
Result: refused, 0 ticks

Decision 17
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.708; letting the simple rule finish from here: 0.708)
Result: refused, 0 ticks

Decision 18
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.702; letting the simple rule finish from here: 0.702)
Result: refused, 0 ticks

Decision 19
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.728; letting the simple rule finish from here: 0.728)
Result: refused, 0 ticks

Decision 20
Time: tick 117; at most 383 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 11 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.666; letting the simple rule finish from here: 0.659)
Result: ok, 10 ticks

Decision 21
Time: tick 127; at most 373 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.757; letting the simple rule finish from here: 0.757)
Result: refused, 0 ticks

Decision 22
Time: tick 127; at most 373 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: wait 10 ticks (expected final score 0.739; letting the simple rule finish from here: 0.656)
Result: ok, 10 ticks

Decision 23
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.577; letting the simple rule finish from here: 0.577)
Result: refused, 0 ticks

Decision 24
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.644; letting the simple rule finish from here: 0.644)
Result: refused, 0 ticks

Decision 25
Time: tick 137; at most 363 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (6, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 4 cells away, about 42 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 8 cells away, about 74 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 2 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 37 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 10 ticks) (expected final score 0.774; letting the simple rule finish from here: 0.774)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 105: final score 0.309, ended at tick 273 with health 62; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 8 cells away, about 52 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 26 ticks) (expected final score 0.373; letting the simple rule finish from here: 0.218)
Result: ok, 24 ticks

Decision 2
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (8, 4), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 4 cells away, about 36 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 42 ticks) (expected final score 0.495; letting the simple rule finish from here: 0.373)
Result: ok, 42 ticks

Decision 3
Time: tick 66; at most 434 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (3, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 1 cells away, about 24 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 24 ticks) (expected final score 0.455; letting the simple rule finish from here: 0.455)
Result: refused, 4 ticks

Decision 4
Time: tick 70; at most 430 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (4, 1), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (10, 9): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (10, 1): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 0 (worth 8.0 now; about 58 ticks) (expected final score 0.154; letting the simple rule finish from here: 0.114)
Result: ok, 58 ticks

Decision 5
Time: tick 128; at most 372 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 17.0, not banked yet. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 17.0; about 17 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: ok, 17 ticks

Decision 6
Time: tick 145; at most 355 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 15 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: ok, 68 ticks

Decision 7
Time: tick 213; at most 287 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (6, 2), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 3 cells away, about 34 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 2 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 6 cells away, about 58 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 34 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 60 ticks

Decision 8
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 9
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 10
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 11
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 12
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 13
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 14
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 15
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 16
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 17
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 18
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 19
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 20
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 21
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 22
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 23
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 24
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

Decision 25
Time: tick 273; at most 227 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 46 % burns now.
You: cell (9, 1), health 62 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 17.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1 (worth 8.0 now; about 10 ticks) (expected final score 0.309; letting the simple rule finish from here: 0.309)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 106: final score 0.303, ended at tick 200 with health 36; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (9, 8): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); 15 cells away, about 80 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.146)
Result: ok, 10 ticks

Decision 2
Time: tick 10; at most 490 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 1.0, not banked yet. Banked so far: 0.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 13 cells away, about 62 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); 15 cells away, about 80 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 14 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 14 ticks

Decision 3
Time: tick 24; at most 476 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 2.0, not banked yet. Banked so far: 0.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); 14 cells away, about 76 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 2.0; about 17 ticks) (expected final score 0.242; letting the simple rule finish from here: 0.242)
Result: ok, 17 ticks

Decision 4
Time: tick 41; at most 459 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 2.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); 15 cells away, about 70 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); 15 cells away, about 70 ticks to walk there and pick it
  item 4 at (14, 6): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  item 7 at (1, 3): worth 1.0 (started at 1); 15 cells away, about 70 ticks to walk there and pick it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); 17 cells away, about 88 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 42 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 42 ticks

Decision 5
Time: tick 83; at most 417 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 2.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 21 ticks

Decision 6
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: ok, 96 ticks

Decision 7
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 8
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 9
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 10
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 11
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 12
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 13
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 14
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 15
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 16
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 17
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 18
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 19
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 20
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 21
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 22
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 23
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 24
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

Decision 25
Time: tick 200; at most 300 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (14, 3), health 36 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 10.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks) (expected final score 0.303; letting the simple rule finish from here: 0.303)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 107: final score 0.516, ended at tick 402 with health 82; 12 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 46 ticks) (expected final score 0.524; letting the simple rule finish from here: 0.524)
Result: ok, 44 ticks

Decision 2
Time: tick 44; at most 456 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (4, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 5 cells away, about 40 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 6 (worth 1.0 now; about 42 ticks) (expected final score 0.903; letting the simple rule finish from here: 0.798)
Result: ok, 42 ticks

Decision 3
Time: tick 86; at most 414 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 9.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 3 cells away, about 32 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: get item 7 (worth 1.0 now; about 18 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.556)
Result: ok, 18 ticks

Decision 4
Time: tick 104; at most 396 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (14, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 5 cells away, about 40 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 40 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.581)
Result: refused, 20 ticks

Decision 5
Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (10, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.573; letting the simple rule finish from here: 0.573)
Result: refused, 0 ticks

Decision 6
Time: tick 124; at most 376 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 9 % burns now.
You: cell (10, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 10.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 0 (worth 1.0 now; about 18 ticks) (expected final score 0.581; letting the simple rule finish from here: 0.573)
Result: ok, 18 ticks

Decision 7
Time: tick 142; at most 358 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (9, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 11.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 38 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 2 cells away, about 18 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 1 cells away, about 24 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 41 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 18 ticks) (expected final score 0.677; letting the simple rule finish from here: 0.532)
Result: ok, 18 ticks

Decision 8
Time: tick 160; at most 340 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (11, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 16.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 5 cells away, about 30 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 2 cells away, about 28 ticks to walk there and pick it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 16.0; about 49 ticks) (expected final score 0.621; letting the simple rule finish from here: 0.589)
Result: ok, 49 ticks

Decision 9
Time: tick 209; at most 291 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 16.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  PERSON 8 at (9, 1): worth 12.0 (started at 12); 9 cells away, about 56 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 56 ticks) (expected final score 0.613; letting the simple rule finish from here: 0.613)
Result: ok, 56 ticks

Decision 10
Time: tick 265; at most 235 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 23 % burns now.
You: cell (8, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 16.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 66 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: get item 2 (worth 1.0 now; about 66 ticks) (expected final score 0.613; letting the simple rule finish from here: 0.613)
Result: refused, 105 ticks

Decision 11
Time: tick 370; at most 130 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (10, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 16.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); 12 cells away, about 106 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): 5 cells away, about 45 ticks to walk there and bank
Chose: get item 1 (worth 1.0 now; about 106 ticks) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: no route, 15 ticks

Decision 12
Time: tick 385; at most 115 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 16.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (2, 3): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (11, 6): worth 1.0 (started at 1); no fire-free route to it
  item 3 at (9, 6): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 1, walking through fire (worth 1.0 now; no fire-free route, time unknown) (expected final score 0.516; letting the simple rule finish from here: 0.516)
Result: episode over, 17 ticks

## Room 108: final score 0.689, ended at tick 377 with health 100; 60 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 2 cells away, about 18 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 10 cells away, about 60 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 30 ticks) (expected final score 0.756; letting the simple rule finish from here: 0.689)
Result: ok, 32 ticks

Decision 2
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (14, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (0, 3): worth 2.0 (started at 2); 17 cells away, about 78 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 13 cells away, about 62 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 15 cells away, about 80 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 80 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 60 ticks

Decision 3
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.678; letting the simple rule finish from here: 0.678)
Result: refused, 0 ticks

Decision 4
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 5
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 6
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 7
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 8
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 9
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 10
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 11
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 12
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 13
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 14
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 15
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 16
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 17
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 18
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 19
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 20
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 21
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 22
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 23
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 24
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

Decision 25
Time: tick 92; at most 408 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 66 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.1 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 3 ticks; 12 cells away, about 58 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 74 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (12, 7): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 0 cells away, about 20 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 57 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 20 ticks) (expected final score 0.689; letting the simple rule finish from here: 0.689)
Result: refused, 0 ticks

(35 later decisions not shown)

## Room 109: final score 0.377, ended at tick 276 with health 0; 8 decisions

Decision 1
Time: tick 0; at most 500 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); 9 cells away, about 56 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 22 ticks) (expected final score 0.350; letting the simple rule finish from here: 0.125)
Result: ok, 20 ticks

Decision 2
Time: tick 20; at most 480 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 0 % burns now.
You: cell (8, 5), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 9 cells away, about 46 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 7 cells away, about 33 ticks to walk there and bank
Chose: get item 5 (worth 5.0 now; about 54 ticks) (expected final score 0.375; letting the simple rule finish from here: 0.244)
Result: no route, 12 ticks

Decision 3
Time: tick 32; at most 468 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (8, 6), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 3.0, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 3 at (10, 9): worth 2.0 (started at 2); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); 7 cells away, about 48 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 5, walking through fire (worth 5.0 now; no fire-free route, time unknown) (expected final score 0.388; letting the simple rule finish from here: 0.000)
Result: ok, 50 ticks

Decision 4
Time: tick 82; at most 418 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 5 % burns now.
You: cell (1, 9), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 2 cells away, about 13 ticks to walk there and bank
Chose: get item 3 (worth 2.0 now; about 46 ticks) (expected final score 0.424; letting the simple rule finish from here: 0.408)
Result: ok, 54 ticks

Decision 5
Time: tick 136; at most 364 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 10), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 8.1, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 1 cells away, about 9 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 54 ticks) (expected final score 0.333; letting the simple rule finish from here: 0.329)
Result: ok, 54 ticks

Decision 6
Time: tick 190; at most 310 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (2, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 4 item(s) worth 10.1, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 5.0 now; about 14 ticks) (expected final score 0.377; letting the simple rule finish from here: 0.377)
Result: ok, 14 ticks

Decision 7
Time: tick 204; at most 296 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (1, 8), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: 5 item(s) worth 15.1, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 15.1; about 17 ticks) (expected final score 0.377; letting the simple rule finish from here: 0.377)
Result: ok, 17 ticks

Decision 8
Time: tick 221; at most 279 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 29 % burns now.
You: cell (1, 11), health 92 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 15.1 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown) (expected final score 0.377; letting the simple rule finish from here: 0.377)
Result: episode over, 55 ticks

# The previous round's program

```python
"""People task: person first with an empty bag, straight home with them, items in multi-pick trips."""


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()        # fire-free get failed
        self.skip_fire = set()   # through-fire get failed
        self.bad = set()         # (tick, command) that failed without using time
        self.hist = []           # (tick, burning_share)
        self.door = None

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return None

    # ---------- helpers ----------
    def _door_cols(self, obs):
        if self.door is None:
            cols = []
            try:
                for c in obs["grid"]["open"]:
                    if c[1] == 5:
                        cols.append(c[0])
            except Exception:
                cols = []
            self.door = cols or [7, 8]
        return self.door

    def _est_home(self, obs, cell):
        i, j = cell
        safe = obs["grid"].get("safe_rows_from", 11)
        if j >= safe:
            return 5
        t = (safe - j) * 4 + 5
        if j <= 4:
            t += min(abs(i - d) for d in self._door_cols(obs)) * 4
        return t

    def _end_in(self, obs):
        tick = obs["tick"]
        share = obs["burning_share"]
        end = obs.get("end_share", 0.5)
        old = None
        for t, s in self.hist:
            if t >= tick - 50 and t < tick:
                old = (t, s)
                break
        if old is None or share <= 0:
            return 10 ** 6
        rate = (share - old[1]) / max(1, tick - old[0])
        if rate <= 1e-6:
            return 10 ** 6
        return 0.7 * (end - share) / rate

    # ---------- main ----------
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            key = tuple(last)
            if not res.get("ticks"):
                self.bad.add((tick, key))
            if last[0] == "get" and len(last) >= 2:
                if len(last) >= 3 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip.add(last[1])
        self.hist.append((tick, obs["burning_share"]))
        if len(self.hist) > 200:
            self.hist = self.hist[-200:]

        def ok(cmd):
            return (tick, tuple(cmd)) not in self.bad

        people = obs.get("people") or {}
        pids = set(people.get("ids") or [])
        bag = obs.get("bag") or []
        with_robot = bool(people.get("with_robot")) or any(b in pids for b in bag)
        health = obs["health"]
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        deadline = min(obs["ticks_left"], self._end_in(obs))
        loss = obs["costs"].get("item_loss_per_tick", 0.02)

        # 1. person aboard: straight home
        if with_robot:
            if home_t is not None and ok(("home",)):
                return ("home",)
            if ok(("home", True)):
                return ("home", True)
            return None

        floor = [i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0.05]
        persons = [i for i in floor if i["id"] in pids or i.get("kind") == "person"]
        pset = set(i["id"] for i in persons)
        things = [i for i in floor if i["id"] not in pset]

        def ev(i):
            v = i["value"]
            t = i["ticks_to_get"] or 0
            if i["burning"]:
                v -= i["start"] * loss * t
            return v

        reach = [i for i in things if i["ticks_to_get"] is not None and i["id"] not in self.skip and ev(i) > 0.05]

        # 2. carrying items
        if bag:
            if home_t is None:
                if ok(("home", True)):
                    return ("home", True)
                return None
            margin = 20
            if home_t + margin >= deadline:
                return ("home",) if ok(("home",)) else ("home", True)
            person_waiting = any(p["ticks_to_get"] is not None and p["value"] >= 4 and p["id"] not in self.skip
                                 for p in persons)
            best, bs = None, 0.0
            for i in reach:
                ttg = i["ticks_to_get"]
                back = self._est_home(obs, i["cell"])
                if ttg > 45 or ttg + back + margin >= deadline:
                    continue
                if person_waiting and ttg > 14:
                    continue
                if obs["burning_share"] > 0.75 * obs.get("end_share", 0.5) and ttg > 14:
                    continue
                extra = max(1.0, ttg + back - home_t)
                s = ev(i) / extra
                if s > bs:
                    best, bs = i, s
            if best is not None and bs >= 0.03 and ok(("get", best["id"])):
                return ("get", best["id"])
            return ("home",) if ok(("home",)) else ("home", True)

        # 3. empty bag: person first
        slow = people.get("slow") or 2
        pc = []
        for p in persons:
            if p["ticks_to_get"] is None or p["id"] in self.skip or p["value"] < 3:
                continue
            back = self._est_home(obs, p["cell"]) * slow
            if p["ticks_to_get"] + back + 10 < deadline:
                pc.append(p)
        if pc:
            p = max(pc, key=lambda x: (x["value"], -x["ticks_to_get"]))
            if ok(("get", p["id"])):
                return ("get", p["id"])

        # 4. empty bag: items
        best, bs = None, 0.0
        for i in reach:
            ttg = i["ticks_to_get"]
            back = self._est_home(obs, i["cell"])
            if ttg + back + 15 >= deadline:
                continue
            s = ev(i) / (ttg + back)
            if s > bs:
                best, bs = i, s
        if best is not None and ok(("get", best["id"])):
            return ("get", best["id"])

        # 5. nothing fire-free left; bag empty so only the trip is at risk
        if health >= 50 and obs["ticks_left"] > 60:
            fp = [p for p in persons if p["value"] >= 4 and p["id"] not in self.skip_fire]
            if fp:
                p = max(fp, key=lambda x: x["value"])
                if ok(("get", p["id"], True)):
                    return ("get", p["id"], True)
            fi = [i for i in things if i["value"] >= 3 and i["id"] not in self.skip_fire]
            if fi:
                i = max(fi, key=lambda x: x["value"])
                if ok(("get", i["id"], True)):
                    return ("get", i["id"], True)
        return None
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_planner/people/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.5116,
   "score": 0.6279,
   "ticks": 361,
   "health": 92.0,
   "died": false,
   "decisions": 7,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 6e-05,
   "slowest_decision": 0.00012,
   "commands": [
    "get 8",
    "home",
    "get 7",
    "get 3",
    "home",
    "get 0",
    "home"
   ]
  },
  "111": {
   "reflex": 0.625,
   "score": 0.625,
   "ticks": 254,
   "health": 0.0,
   "died": true,
   "decisions": 6,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 7e-05,
   "commands": [
    "get 8",
    "home",
    "get 2",
    "get 7",
    "home",
    "get 1 True [episode over]"
   ]
  },
  "112": {
   "reflex": 0.5,
   "score": 0.75,
   "ticks": 427,
   "health": 32.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 5e-05,
   "commands": [
    "get 8",
    "home",
    "get 3",
    "get 6",
    "get 2",
    "get 7",
    "get 1",
    "get 5",
    "home",
    "get 4 True",
    "home True"
   ]
  },
  "113": {
   "reflex": 0.0,
   "score": 0.0,
   "ticks": 216,
   "health": 0.0,
   "died": true,
   "decisions": 3,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 4e-05,
   "commands": [
    "get 8",
    "home [no route]",
    "home True [episode over]"
   ]
  },
  "114": {
   "reflex": 0.0,
   "score": 0.0,
   "ticks": 217,
   "health": 0.0,
   "died": true,
   "decisions": 3,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 5e-05,
   "commands": [
    "get 8",
    "home [no route]",
    "home True [episode over]"
   ]
  },
  "115": {
   "reflex": 0.0,
   "score": 0.0,
   "ticks": 266,
   "health": 0.0,
   "died": true,
   "decisions": 3,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 5e-05,
   "commands": [
    "get 8",
    "home [no route]",
    "home True [episode over]"
   ]
  },
  "116": {
   "reflex": 0.6875,
   "score": 0.6875,
   "ticks": 329,
   "health": 0.0,
   "died": true,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 4e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 8",
    "home",
    "get 4",
    "get 1",
    "get 3",
    "home",
    "get 6 True",
    "home True [episode over]"
   ]
  },
  "117": {
   "reflex": 0.6944,
   "score": 0.7222,
   "ticks": 427,
   "health": 78.0,
   "died": false,
   "decisions": 9,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 8",
    "home",
    "get 6",
    "get 1",
    "home",
    "get 5",
    "home",
    "get 4 True",
    "home [episode over]"
   ]
  },
  "118": {
   "reflex": 0.0,
   "score": 0.5588,
   "ticks": 362,
   "health": 52.0,
   "died": false,
   "decisions": 8,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 3e-05,
   "slowest_decision": 6e-05,
   "commands": [
    "get 8",
    "home [no route]",
    "home True",
    "get 5",
    "get 0",
    "get 1",
    "get 4",
    "home"
   ]
  },
  "119": {
   "reflex": 0.0,
   "score": 0.0,
   "ticks": 171,
   "health": 0.0,
   "died": true,
   "decisions": 3,
   "illegal": 0,
   "raised": 0,
   "failed": 2,
   "seconds_per_decision": 2e-05,
   "slowest_decision": 5e-05,
   "commands": [
    "get 8",
    "home [no route]",
    "home True [episode over]"
   ]
  }
 },
 "n": 10,
 "mean": 0.3971,
 "deaths": 6,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 3e-05,
 "slowest_decision": 0.00012,
 "reflex_mean": 0.3019,
 "gap_to_reflex": 0.0953,
 "gap_interval": [
  0.0116,
  0.2176
 ],
 "ahead_level_behind": [
  4,
  6,
  0
 ]
}

# The task

The program will play the people task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.