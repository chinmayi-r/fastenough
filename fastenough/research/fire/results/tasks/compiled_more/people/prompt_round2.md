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

# Recorded games of the slow agent on training rooms (what it saw, what it chose, what happened)

## Room 100: final score 0.350, ended at tick 362 with health 28; 6 decisions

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
Chose: get item 8 (worth 12.0 now; about 68 ticks), after 6.0 s of thinking (60 ticks standing)
Result: no route, 0 ticks

Decision 2
Time: tick 60; at most 440 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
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
  item 7 at (13, 0): worth 3.4 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 21 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 42 ticks), after 4.4 s of thinking (45 ticks standing)
Result: ok, 40 ticks

Decision 3
Time: tick 145; at most 355 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (5, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 2 at (4, 1): worth 5.0 (started at 5); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 10 cells away, about 45 ticks to walk there and bank
Chose: get item 2 (worth 5.0 now; about 14 ticks), after 3.6 s of thinking (37 ticks standing)
Result: ok, 14 ticks

Decision 4
Time: tick 196; at most 304 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (5, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 13.0, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 12 cells away, about 58 ticks to walk there and pick it
  item 1 at (6, 4): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 3 at (6, 1): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 4 at (7, 8): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 11 cells away, about 54 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 11 cells away, about 49 ticks to walk there and bank
Chose: get item 1 (worth 2.0 now; about 14 ticks), after 5.5 s of thinking (56 ticks standing)
Result: ok, 14 ticks

Decision 5
Time: tick 266; at most 234 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 28 % burns now.
You: cell (5, 3), health 68 of 100. At health 0 the episode ends and the bag is lost.
Bag: 3 item(s) worth 14.7, not banked yet. Banked so far: 0.0 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (7, 8): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (2, 6): worth 2.0 (started at 2); no fire-free route to it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 14.7; no fire-free route, time unknown), after 2.9 s of thinking (29 ticks standing)
Result: ok, 45 ticks

Decision 6
Time: tick 340; at most 160 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (7, 11), health 28 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 14.7 of 42.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 6): worth 2.0 (started at 2); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (6, 1): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (7, 8): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (2, 6): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (13, 0): worth 0.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 0 ticks; no fire-free route to it
  PERSON 8 at (15, 1): worth 0.0 (started at 12), BURNING: loses 0.60 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 2.0 now; about 18 ticks), after 2.7 s of thinking (28 ticks standing)
Result: (the episode ended first)

## Room 101: final score 0.273, ended at tick 308 with health 8; 3 decisions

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
Chose: get item 8 (worth 12.0 now; about 44 ticks), after 3.6 s of thinking (36 ticks standing)
Result: ok, 42 ticks

Decision 2
Time: tick 78; at most 422 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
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
Chose: go to the safe strip and bank the bag (worth 12.0; about 77 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 155 ticks

Decision 3
Time: tick 253; at most 247 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 39 % burns now.
You: cell (7, 11), health 12 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.0 of 44.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (0, 7): worth 1.0 (started at 1); 9 cells away, about 46 ticks to walk there and pick it
  item 1 at (6, 4): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (0, 8): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (13, 3): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (5, 6): worth 7.0 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 44 ticks; 6 cells away, about 34 ticks to walk there and pick it
  item 5 at (15, 10): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (2, 7): worth 2.0 (started at 2); 7 cells away, about 38 ticks to walk there and pick it
  item 7 at (2, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 42 ticks), after 5.5 s of thinking (56 ticks standing)
Result: (the episode ended first)

## Room 102: final score 0.488, ended at tick 480 with health 86; 7 decisions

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
Chose: get item 8 (worth 12.0 now; about 48 ticks), after 4.2 s of thinking (43 ticks standing)
Result: ok, 46 ticks

Decision 2
Time: tick 89; at most 411 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (10, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 2): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (10, 2): worth 2.0 (started at 2); 0 cells away, about 10 ticks to walk there and pick it
  item 3 at (8, 7): worth 5.0 (started at 5); 5 cells away, about 50 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 11 cells away, about 98 ticks to walk there and pick it
  item 5 at (3, 4): worth 5.0 (started at 5); 6 cells away, about 58 ticks to walk there and pick it
  item 6 at (12, 4): worth 3.0 (started at 3); 1 cells away, about 18 ticks to walk there and pick it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 10 cells away, about 85 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 12.0; about 85 ticks), after 2.2 s of thinking (22 ticks standing)
Result: ok, 155 ticks

Decision 3
Time: tick 266; at most 234 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 32 % burns now.
You: cell (8, 11), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (8, 7): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (14, 7): worth 3.0 (started at 3); 8 cells away, about 42 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.2 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 4 ticks; no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 3 (worth 5.0 now; about 22 ticks), after 3.0 s of thinking (30 ticks standing)
Result: ok, 22 ticks

Decision 4
Time: tick 318; at most 182 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 35 % burns now.
You: cell (8, 8), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 5.0, not banked yet. Banked so far: 12.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (14, 7): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 4 (worth 3.0 now; about 30 ticks), after 7.9 s of thinking (79 ticks standing)
Result: ok, 30 ticks

Decision 5
Time: tick 427; at most 73 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 43 % burns now.
You: cell (13, 8), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 8.0, not banked yet. Banked so far: 12.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 5 cells away, about 30 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks), after 0.6 s of thinking (7 ticks standing)
Result: ok, 17 ticks

Decision 6
Time: tick 451; at most 49 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 44 % burns now.
You: cell (13, 11), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.8 s of thinking (8 ticks standing)
Result: ok, 10 ticks

Decision 7
Time: tick 469; at most 31 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (13, 11), health 86 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 20.0 of 41.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 2): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 1 at (6, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (10, 2): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (3, 4): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 6 at (12, 4): worth 0.0 (started at 3), BURNING: loses 0.06 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 7 at (8, 6): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; 8 cells away, about 42 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: wait 10 ticks, after 0.6 s of thinking (6 ticks standing)
Result: episode over, 5 ticks

## Room 103: final score 0.000, ended at tick 199 with health 0; 3 decisions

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
Chose: get item 0 (worth 8.0 now; about 30 ticks), after 4.0 s of thinking (41 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 69; at most 431 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (8, 3), health 32 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): 12 cells away, about 53 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 53 ticks), after 5.6 s of thinking (57 ticks standing)
Result: no route, 0 ticks

Decision 3
Time: tick 126; at most 374 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 27 % burns now.
You: cell (8, 3), health 32 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 49.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (14, 1): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (0, 0): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  item 3 at (13, 0): worth 3.0 (started at 3); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (0, 4): worth 3.0 (started at 3); 7 cells away, about 38 ticks to walk there and pick it
  item 5 at (11, 3): worth 1.0 (started at 1); 2 cells away, about 18 ticks to walk there and pick it
  item 6 at (5, 4): worth 3.0 (started at 3); 2 cells away, about 18 ticks to walk there and pick it
  item 7 at (0, 2): worth 8.0 (started at 8); 7 cells away, about 38 ticks to walk there and pick it
  PERSON 8 at (2, 1): worth 12.0 (started at 12); 6 cells away, about 44 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 8.0; no fire-free route, time unknown), after 5.6 s of thinking (56 ticks standing)
Result: episode over, 17 ticks

## Room 104: final score 0.267, ended at tick 328 with health 80; 5 decisions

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
Chose: get item 8 (worth 12.0 now; about 44 ticks), after 2.8 s of thinking (29 ticks standing)
Result: ok, 42 ticks

Decision 2
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 6 % burns now.
You: cell (7, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); 3 cells away, about 34 ticks to walk there and pick it
  item 1 at (12, 9): worth 5.0 (started at 5); 9 cells away, about 82 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 9 cells away, about 82 ticks to walk there and pick it
  item 3 at (14, 1): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 11 cells away, about 98 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 5 cells away, about 50 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 8 cells away, about 69 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 12.0; about 69 ticks), after 2.3 s of thinking (23 ticks standing)
Result: ok, 125 ticks

Decision 3
Time: tick 219; at most 281 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 25 % burns now.
You: cell (7, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 1 at (12, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (2, 9): worth 3.0 (started at 3); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 4 at (5, 7): worth 8.0 (started at 8); 4 cells away, about 26 ticks to walk there and pick it
  item 5 at (13, 10): worth 2.0 (started at 2); 5 cells away, about 30 ticks to walk there and pick it
  item 6 at (7, 9): worth 3.0 (started at 3); 1 cells away, about 14 ticks to walk there and pick it
  item 7 at (6, 5): worth 5.0 (started at 5); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 3.8 s of thinking (39 ticks standing)
Result: ok, 26 ticks

Decision 4
Time: tick 284; at most 216 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 36 % burns now.
You: cell (6, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 12.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 1 at (12, 9): worth 5.0 (started at 5); no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (7, 9): worth 3.0 (started at 3); 0 cells away, about 10 ticks to walk there and pick it
  item 7 at (6, 5): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: get item 6 (worth 3.0 now; about 10 ticks), after 2.7 s of thinking (28 ticks standing)
Result: ok, 10 ticks

Decision 5
Time: tick 322; at most 178 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 47 % burns now.
You: cell (6, 8), health 92 of 100. You are standing IN FIRE and lose 2 health per tick. At health 0 the episode ends and the bag is lost.
Bag: 2 item(s) worth 11.0, not banked yet. Banked so far: 12.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 3): worth 2.0 (started at 2); no fire-free route to it
  item 1 at (12, 9): worth 2.7 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 27 ticks; no fire-free route to it
  item 2 at (2, 9): worth 3.0 (started at 3); 3 cells away, about 22 ticks to walk there and pick it
  item 3 at (14, 1): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 5 at (13, 10): worth 1.4 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 35 ticks; no fire-free route to it
  item 7 at (6, 5): worth 0.0 (started at 5), BURNING: loses 0.10 per tick, worth nothing in 0 ticks; no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 2 (worth 3.0 now; about 22 ticks), after 4.4 s of thinking (45 ticks standing)
Result: (the episode ended first)

## Room 105: final score 0.145, ended at tick 278 with health 0; 5 decisions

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
Chose: get item 0 (worth 8.0 now; about 14 ticks), after 2.1 s of thinking (21 ticks standing)
Result: ok, 14 ticks

Decision 2
Time: tick 35; at most 465 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 1 % burns now.
You: cell (9, 8), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 5 cells away, about 30 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 10 cells away, about 50 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 9 cells away, about 56 ticks to walk there and pick it
Safe strip (rows 11 and above): 3 cells away, about 17 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 17 ticks), after 2.8 s of thinking (28 ticks standing)
Result: ok, 17 ticks

Decision 3
Time: tick 80; at most 420 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 7 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 11 cells away, about 54 ticks to walk there and pick it
  item 2 at (9, 3): worth 8.0 (started at 8); 8 cells away, about 42 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 11 cells away, about 54 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 16 cells away, about 74 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 16 cells away, about 74 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); 12 cells away, about 68 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 2 (worth 8.0 now; about 42 ticks), after 4.7 s of thinking (48 ticks standing)
Result: no route, 0 ticks

Decision 4
Time: tick 128; at most 372 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (9, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); no fire-free route to it
  item 2 at (9, 3): worth 8.0 (started at 8); no fire-free route to it
  item 3 at (8, 0): worth 1.0 (started at 1); no fire-free route to it
  item 4 at (0, 3): worth 8.0 (started at 8); no fire-free route to it
  item 5 at (13, 1): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 0): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (4, 1): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (5, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown), after 3.6 s of thinking (37 ticks standing)
Result: ok, 68 ticks

Decision 5
Time: tick 233; at most 267 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 33 % burns now.
You: cell (6, 2), health 50 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 8.0 of 55.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 1 at (10, 1): worth 8.0 (started at 8); 4 cells away, about 42 ticks to walk there and pick it
  item 2 at (9, 3): worth 1.9 (started at 8), BURNING: loses 0.16 per tick, worth nothing in 12 ticks; 5 cells away, about 50 ticks to walk there and pick it
  item 3 at (8, 0): worth 1.0 (started at 1); 2 cells away, about 26 ticks to walk there and pick it
  item 4 at (0, 3): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 5 at (13, 1): worth 1.0 (started at 1); 7 cells away, about 66 ticks to walk there and pick it
  item 6 at (2, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (4, 1): worth 8.0 (started at 8); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 12.0; no fire-free route, time unknown), after 2.5 s of thinking (25 ticks standing)
Result: episode over, 20 ticks

## Room 106: final score 0.242, ended at tick 266 with health 12; 4 decisions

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
Chose: get item 4 (worth 8.0 now; about 26 ticks), after 5.9 s of thinking (60 ticks standing)
Result: ok, 28 ticks

Decision 2
Time: tick 88; at most 412 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (13, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 2 at (9, 9): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 2.3 s of thinking (23 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 132; at most 368 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 10 % burns now.
You: cell (13, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 2 at (9, 9): worth 0.4 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 19 ticks; 4 cells away, about 26 ticks to walk there and pick it
  item 3 at (13, 4): worth 5.0 (started at 5); no fire-free route to it
  item 5 at (11, 0): worth 1.0 (started at 1); no fire-free route to it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
  PERSON 8 at (15, 4): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown), after 3.4 s of thinking (34 ticks standing)
Result: ok, 96 ticks

Decision 4
Time: tick 262; at most 238 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 48 % burns now.
You: cell (14, 3), health 12 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 8.0 of 33.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (3, 0): worth 3.0 (started at 3); no fire-free route to it
  item 1 at (9, 8): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 2 at (9, 9): worth 0.0 (started at 1), BURNING: loses 0.02 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (13, 4): worth 5.0 (started at 5); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (11, 0): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 6 at (2, 1): worth 1.0 (started at 1); no fire-free route to it
  item 7 at (1, 3): worth 1.0 (started at 1); no fire-free route to it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 3 (worth 5.0 now; about 10 ticks), after 6.7 s of thinking (67 ticks standing)
Result: (the episode ended first)

## Room 107: final score 0.387, ended at tick 402 with health 82; 4 decisions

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
Chose: get item 8 (worth 12.0 now; about 44 ticks), after 2.9 s of thinking (29 ticks standing)
Result: ok, 42 ticks

Decision 2
Time: tick 71; at most 429 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 3 % burns now.
You: cell (8, 2), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 1 cells away, about 18 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 5 cells away, about 50 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 7 cells away, about 66 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 3 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 3 cells away, about 34 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 5 cells away, about 50 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 4 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 6 cells away, about 58 ticks to walk there and pick it
Safe strip (rows 11 and above): 9 cells away, about 77 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 12.0; about 77 ticks), after 1.9 s of thinking (20 ticks standing)
Result: ok, 140 ticks

Decision 3
Time: tick 231; at most 269 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 19 % burns now.
You: cell (8, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 12.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 13 cells away, about 62 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 4 cells away, about 26 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 11 cells away, about 54 ticks to walk there and pick it
  item 5 at (3, 4): worth 8.0 (started at 8); 12 cells away, about 58 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 12 cells away, about 58 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 5 (worth 8.0 now; about 58 ticks), after 3.8 s of thinking (38 ticks standing)
Result: ok, 58 ticks

Decision 4
Time: tick 327; at most 173 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 34 % burns now.
You: cell (4, 3), health 90 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 12.0 of 31.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (8, 4): worth 1.0 (started at 1); 3 cells away, about 22 ticks to walk there and pick it
  item 1 at (2, 3): worth 1.0 (started at 1); 1 cells away, about 14 ticks to walk there and pick it
  item 2 at (11, 6): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 3 at (9, 6): worth 1.0 (started at 1); 6 cells away, about 34 ticks to walk there and pick it
  item 4 at (12, 2): worth 5.0 (started at 5); 7 cells away, about 38 ticks to walk there and pick it
  item 6 at (13, 2): worth 1.0 (started at 1); 8 cells away, about 42 ticks to walk there and pick it
  item 7 at (15, 2): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
Safe strip (rows 11 and above): 14 cells away, about 61 ticks to walk there and bank
Chose: get item 4 (worth 5.0 now; about 38 ticks), after 4.9 s of thinking (50 ticks standing)
Result: episode over, 25 ticks

## Room 108: final score 0.178, ended at tick 500 with health 32; 6 decisions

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
Chose: get item 7 (worth 8.0 now; about 18 ticks), after 5.2 s of thinking (52 ticks standing)
Result: ok, 20 ticks

Decision 2
Time: tick 72; at most 428 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (11, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 8.0, not banked yet. Banked so far: 0.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 2 cells away, about 18 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.9 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 23 ticks; 14 cells away, about 66 ticks to walk there and pick it
  item 3 at (15, 8): worth 5.0 (started at 5); 3 cells away, about 22 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 10 cells away, about 50 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 9 cells away, about 46 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 12 cells away, about 68 ticks to walk there and pick it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: go to the safe strip and bank the bag (worth 8.0; about 21 ticks), after 3.1 s of thinking (32 ticks standing)
Result: ok, 21 ticks

Decision 3
Time: tick 125; at most 375 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 4 % burns now.
You: cell (11, 11), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 8.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 6 cells away, about 34 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (15, 8): worth 5.0 (started at 5); 5 cells away, about 30 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 14 cells away, about 66 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 8 cells away, about 42 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 13 cells away, about 62 ticks to walk there and pick it
  PERSON 8 at (14, 3): worth 12.0 (started at 12); 16 cells away, about 84 ticks to walk there and pick it
Safe strip (rows 11 and above): 0 cells away, about 5 ticks to walk there and bank
Chose: get item 8 (worth 12.0 now; about 84 ticks), after 4.9 s of thinking (50 ticks standing)
Result: ok, 84 ticks

Decision 4
Time: tick 259; at most 241 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 12 % burns now.
You: cell (13, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 8.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); 14 cells away, about 122 ticks to walk there and pick it
  item 1 at (6, 9): worth 5.0 (started at 5); 11 cells away, about 98 ticks to walk there and pick it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (15, 8): worth 5.0 (started at 5); 15 cells away, about 130 ticks to walk there and pick it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); 16 cells away, about 138 ticks to walk there and pick it
  item 6 at (11, 4): worth 8.0 (started at 8); 1 cells away, about 18 ticks to walk there and pick it
Safe strip (rows 11 and above): 13 cells away, about 109 ticks to walk there and bank
Chose: get item 6 (worth 8.0 now; about 18 ticks), after 3.4 s of thinking (34 ticks standing)
Result: refused, 15 ticks

Decision 5
Time: tick 308; at most 192 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 18 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 8.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it
  item 1 at (6, 9): worth 5.0 (started at 5); no fire-free route to it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (11, 4): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: get item 6 (worth 8.0 now; about 10 ticks), after 5.2 s of thinking (53 ticks standing)
Result: refused, 0 ticks

Decision 6
Time: tick 361; at most 139 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 24 % burns now.
You: cell (12, 3), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 8.0 of 45.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (14, 6): worth 2.0 (started at 2); no fire-free route to it
  item 1 at (6, 9): worth 5.0 (started at 5); no fire-free route to it
  item 2 at (0, 3): worth 0.0 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 0 ticks; no fire-free route to it
  item 3 at (15, 8): worth 5.0 (started at 5); no fire-free route to it
  item 4 at (12, 3): worth 1.0 (started at 1); 0 cells away, about 10 ticks to walk there and pick it
  item 5 at (2, 10): worth 2.0 (started at 2); no fire-free route to it
  item 6 at (11, 4): worth 8.0 (started at 8); 0 cells away, about 10 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 12.0; no fire-free route, time unknown), after 7.0 s of thinking (71 ticks standing)
Result: episode over, 68 ticks

## Room 109: final score 0.000, ended at tick 259 with health 0; 3 decisions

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
Chose: get item 8 (worth 12.0 now; about 56 ticks), after 3.3 s of thinking (33 ticks standing)
Result: no route, 0 ticks

Decision 2
Time: tick 33; at most 467 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 2 % burns now.
You: cell (9, 7), health 100 of 100. At health 0 the episode ends and the bag is lost.
Bag: empty. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); no fire-free route to it
  item 1 at (1, 7): worth 2.0 (started at 2); 10 cells away, about 50 ticks to walk there and pick it
  item 2 at (7, 3): worth 2.0 (started at 2); no fire-free route to it
  item 3 at (10, 9): worth 2.0 (started at 2); 1 cells away, about 14 ticks to walk there and pick it
  item 4 at (9, 4): worth 3.0 (started at 3); no fire-free route to it
  item 5 at (0, 10): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 6 at (0, 8): worth 5.0 (started at 5); 10 cells away, about 50 ticks to walk there and pick it
  item 7 at (1, 4): worth 8.0 (started at 8); no fire-free route to it
  PERSON 8 at (12, 1): worth 12.0 (started at 12); no fire-free route to it
Safe strip (rows 11 and above): 4 cells away, about 21 ticks to walk there and bank
Chose: get item 8, walking through fire (worth 12.0 now; no fire-free route, time unknown), after 4.4 s of thinking (44 ticks standing)
Result: ok, 54 ticks

Decision 3
Time: tick 131; at most 369 ticks are left (one tick is 0.1 s). The episode also ends when 50 % of the floor burns; 13 % burns now.
You: cell (11, 2), health 68 of 100. At health 0 the episode ends and the bag is lost.
Bag: 1 item(s) worth 12.0, not banked yet. Banked so far: 0.0 of 40.0.
People: 1 person(s) (P on the map), worth 12 each. "get" helps a person up in 20 ticks, only with an empty bag; then you walk 2 times slower and pick nothing else until you bank. A person in fire loses 5 % of their value per tick. A person is WITH YOU now.
Items on the floor:
  item 0 at (1, 0): worth 1.0 (started at 1); 10 cells away, about 90 ticks to walk there and pick it
  item 1 at (1, 7): worth 2.0 (started at 2); no fire-free route to it
  item 2 at (7, 3): worth 2.0 (started at 2); 3 cells away, about 34 ticks to walk there and pick it
  item 3 at (10, 9): worth 0.3 (started at 2), BURNING: loses 0.04 per tick, worth nothing in 7 ticks; no fire-free route to it
  item 4 at (9, 4): worth 3.0 (started at 3); 2 cells away, about 26 ticks to walk there and pick it
  item 5 at (0, 10): worth 5.0 (started at 5); no fire-free route to it
  item 6 at (0, 8): worth 5.0 (started at 5); no fire-free route to it
  item 7 at (1, 4): worth 8.0 (started at 8); 10 cells away, about 90 ticks to walk there and pick it
Safe strip (rows 11 and above): no fire-free route to it
Chose: go to the safe strip, walking through fire and bank the bag (worth 12.0; no fire-free route, time unknown), after 7.5 s of thinking (75 ticks standing)
Result: episode over, 53 ticks

# The previous round's program

```python
import math
import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        costs = rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4)
        self.pick = costs.get("pick_ticks", 10)
        self.drop = costs.get("drop_ticks", 5)
        self.loss = costs.get("item_loss_per_tick", 0.02)
        self.end_share = rules.get("end_share", 0.5)
        self.hist = []            # (tick, burning share)
        self.skip = {}            # item id -> tick until which it is skipped
        self.force_fire = False   # last plain "home" failed
        self.ptpc_learned = None  # learned ticks per cell while carrying a person
        self.pending_home = None  # (cells, carrying_person) for the home under way

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    h = obs.get("home") or {}
                    return ("home", True) if h.get("cells_away") is None else ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------ helpers
    def _nbrs(self, c):
        for di, dj in N4:
            yield (c[0] + di, c[1] + dj)

    def _bfs(self, sources, passable):
        dist = {}
        dq = deque()
        for s in sources:
            if s not in dist:
                dist[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            d = dist[c] + 1
            for n in self._nbrs(c):
                if n in passable and n not in dist:
                    dist[n] = d
                    dq.append(n)
        return dist

    def _latest(self, tpc_x, margin):
        """Latest time one may stand on each cell and still bank safely (forecast)."""
        L = {}
        heap = []
        for c in self.safe:
            v = min(self.E.get(c, INF) - margin, self.T_end - self.drop)
            if v >= self.tick:
                L[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if L.get(c) != v:
                continue
            for n in self._nbrs(c):
                if n not in self.walk:
                    continue
                cand = min(v - tpc_x, self.E.get(n, INF) - margin)
                if cand >= self.tick and cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(heap, (-cand, n))
        return L

    def _fwd(self, start, t0, tpc_x, margin):
        arr = {start: t0}
        dq = deque([start])
        while dq:
            c = dq.popleft()
            t = arr[c] + tpc_x
            if t > self.T_end:
                continue
            for n in self._nbrs(c):
                if n in self.walk and n not in arr and t <= self.E.get(n, INF) - margin:
                    arr[n] = t
                    dq.append(n)
        return arr

    def _home(self, pos, t, carrying):
        L = self.Lp if carrying else self.Ln
        tp = self.ptpc if carrying else self.tpc
        if pos in L and t <= L[pos] and pos in self.hd:
            return t + self.hd[pos] * tp + self.drop
        best = None
        for n in self._nbrs(pos):
            if n in L and n in self.hd and t + tp <= L[n]:
                f = t + tp + self.hd[n] * tp + self.drop
                if best is None or f < best:
                    best = f
        return best

    def _val(self, rec, t):
        v = rec["value"]
        if rec["burning"]:
            tb = self.tick
        else:
            tb = self.E.get(rec["cell"], INF)
        if t > tb:
            v -= rec["lr"] * (t - tb)
        return max(0.0, v)

    def _safe_spot(self, pos):
        c = pos
        if c not in self.hd:
            nb = [n for n in self._nbrs(c) if n in self.hd]
            if not nb:
                return c
            c = min(nb, key=lambda n: self.hd[n])
        for _ in range(100):
            d = self.hd[c]
            if d == 0:
                return c
            nxt = None
            for n in self._nbrs(c):
                if self.hd.get(n, INF) < d:
                    nxt = n
                    break
            if nxt is None:
                return c
            c = nxt
        return c

    def _disc(self, t):
        return max(0.3, 1.0 - 0.0008 * (t - self.tick))

    # ------------------------------------------------------------------ planning
    def _prepare(self, relaxed):
        re = self.rate_eff * (1.4 if relaxed else 1.0)
        E = {}
        for c in self.floor:
            if c in self.burning:
                E[c] = -INF
            else:
                d = self.fdist.get(c)
                E[c] = INF if d is None else self.tick + d * re
        self.E = E
        self.m_go0 = 2 if relaxed else 4
        self.Ln = self._latest(self.tpc, 3 if relaxed else 6)
        self.Lp = self._latest(self.ptpc, 5 if relaxed else 10) if self.has_people else {}

    def _options(self, pos, t, bag_n, carrying, items):
        opts = []
        if carrying:
            ht = self._home(pos, t, True)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
            return opts
        if bag_n:
            ht = self._home(pos, t, False)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
        m_go = self.m_go0 + (4 if bag_n else 0)
        arr = self._fwd(pos, t, self.tpc, m_go)
        for k, rec in items.items():
            is_p = rec["kind"] == "person"
            if is_p and bag_n:
                continue
            ci, cj = rec["cell"]
            best = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    r = (ci + di, cj + dj)
                    ta = arr.get(r)
                    if ta is None or r not in self.hd:
                        continue
                    if is_p:
                        td = ta + self.help
                        if td > self.E.get(r, INF) - m_go or td > self.Lp.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.ptpc + self.drop
                    else:
                        td = ta + self.pick
                        if td > self.E.get(r, INF) - m_go or td > self.Ln.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.tpc + self.drop
                    if best is None or fin < best[2]:
                        best = (r, td, fin, ta)
            if best is not None:
                v = self._val(rec, best[3])
                if v > 0.05:
                    opts.append(("get", k, best[0], best[1], best[2], v))
        return opts

    def _base(self, pos, t, bag_n, carrying, items):
        opts = self._options(pos, t, bag_n, carrying, items)
        if not opts:
            return None
        if carrying:
            return opts[0]
        homes = [o for o in opts if o[0] == "home"]
        gets = [o for o in opts if o[0] == "get"]
        if bag_n == 0:
            if not gets:
                return None
            return max(gets, key=lambda o: o[5] / max(1.0, o[4] - t))
        if not homes:
            return None
        hf = homes[0][4]
        best, bs = None, 0.0
        for o in gets:
            extra = max(1.0, o[4] - hf)
            sep = 2 * self.hd.get(o[2], 0) * self.tpc + self.pick + self.drop
            if extra <= sep and o[5] / extra > bs:
                best, bs = o, o[5] / extra
        return best if best is not None else homes[0]

    def _rollout(self, pos, t, bag_v, bag_n, carrying, items, first):
        total = 0.0
        items = dict(items)
        act = first
        steps = 0
        while act is not None and steps < 25:
            steps += 1
            kind, k, r, td, fin, v = act
            if kind == "home":
                total += bag_v * self._disc(fin)
                bag_v, bag_n, carrying = 0.0, 0, False
                t = fin
                pos = self._safe_spot(pos)
            else:
                rec = items.pop(k, None)
                if rec is None:
                    break
                pos, t = r, td
                bag_v += v
                bag_n += 1
                if rec["kind"] == "person":
                    carrying = True
            act = self._base(pos, t, bag_n, carrying, items)
        return total, t

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        self.tick = tick
        costs = obs.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", self.tpc)
        self.pick = costs.get("pick_ticks", self.pick)
        self.drop = costs.get("drop_ticks", self.drop)
        self.loss = costs.get("item_loss_per_tick", self.loss)
        end_share = obs.get("end_share", self.end_share) or 0.5

        # ---- learn from the last result
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if res.get("done"):
                if last[0] == "home":
                    self.force_fire = False
                    ph = self.pending_home
                    if ph and ph[1] and ph[0]:
                        s = (res.get("ticks", 0) - self.drop) / float(ph[0])
                        if s > 0:
                            s = min(max(s, self.tpc), 6 * self.tpc)
                            self.ptpc_learned = s if self.ptpc_learned is None else 0.5 * (self.ptpc_learned + s)
            else:
                if last[0] == "get" and len(last) > 1:
                    self.skip[last[1]] = tick + 40
                elif last[0] == "home":
                    self.force_fire = True
        self.pending_home = None

        # ---- grid
        g = obs["grid"]
        walls = set(tuple(c) for c in g.get("walls", []))
        openc = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        sfrom = g.get("safe_rows_from", 11)
        self.burning = burning
        self.floor = (openc | burning) - walls
        self.walk = openc - burning - walls
        self.safe = [c for c in self.walk if c[1] >= sfrom]

        robot = obs["robot"]
        pos = tuple(robot["cell"])
        in_fire = bool(robot.get("in_fire")) or pos in burning
        in_safe = bool(robot.get("in_safe"))

        people = obs.get("people") or None
        self.has_people = bool(people)
        pids = set(people.get("ids") or []) if people else set()
        ploss = (people.get("loss_per_tick_in_fire", 0.05) if people else 0.05)
        self.help = (people.get("help_up_ticks", 20) if people else 20)
        pslow = (people.get("slow", 2) if people else 2)
        self.ptpc = self.ptpc_learned if self.ptpc_learned else self.tpc * pslow * 1.9

        bag = list(obs.get("bag") or [])
        bag_n = len(bag)
        bag_v = float(obs.get("bag_value") or 0.0)
        carrying = any(b in pids for b in bag)
        if people and bag_n and people.get("with_robot"):
            carrying = True

        # ---- fire model
        self.fdist = self._bfs(list(burning), self.floor) if burning else {}
        n = len(burning)
        if tick >= 25 and n >= 2:
            rate = tick / max(1.0, math.sqrt(n / 2.0))
            self.rate_eff = min(35.0, max(8.0, 0.55 * rate))
        else:
            self.rate_eff = 12.0

        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        cap = tick + obs.get("ticks_left", 500 - tick) - 1
        t_share = INF
        if share > 0 and tick > 0:
            rem = end_share - share
            quad = tick * math.sqrt(end_share / share) - tick
            lin = INF
            old = None
            for (tt, ss) in self.hist:
                if tt <= tick - 30:
                    old = (tt, ss)
            if old is not None and share > old[1]:
                lin = rem / ((share - old[1]) / float(tick - old[0]))
            if share < 0.12:
                if lin < INF:
                    t_share = tick + max(quad, 0.6 * lin)
            else:
                t_share = tick + min(quad, 0.85 * lin)
        self.T_end = min(cap, t_share) - 3

        self.hd = self._bfs(self.safe, self.walk)

        # ---- items
        items = {}
        for rec in obs.get("items", []):
            if rec.get("where") != "floor":
                continue
            k = rec["id"]
            if self.skip.get(k, -1) > tick:
                continue
            if (rec.get("value") or 0) <= 0.05:
                continue
            if rec.get("cells_away") is None and not in_fire:
                continue
            kind = rec.get("kind", "item")
            if k in pids:
                kind = "person"
            start = rec.get("start", rec["value"])
            cell = tuple(rec["cell"])
            items[k] = {
                "cell": cell,
                "value": float(rec["value"]),
                "kind": kind,
                "burning": bool(rec.get("burning")) or cell in burning,
                "lr": start * (ploss if kind == "person" else self.loss),
            }

        # ---- plan
        for relaxed in (False, True):
            self._prepare(relaxed)
            opts = self._options(pos, tick, bag_n, carrying, items)
            if not opts:
                continue
            best = None
            for o in opts:
                val, tend = self._rollout(pos, tick, bag_v, bag_n, carrying, items, o)
                key = val - 0.0001 * tend
                if best is None or key > best[0]:
                    best = (key, o)
            return self._command(best[1], obs, pos, in_fire, carrying)

        # ---- nothing safe
        if bag_n:
            return self._command(("home", None, None, None, None, 0.0), obs, pos, in_fire, carrying)
        left = any(r.get("where") == "floor" and (r.get("value") or 0) > 0.05 for r in obs.get("items", []))
        if not left or obs.get("ticks_left", 0) < 15:
            return None
        if in_fire:
            d = self._bfs([pos], self.floor)
            cands = [c for c in d if c in self.walk]
            if cands:
                tgt = min(cands, key=lambda c: (d[c], -c[1]))
                return ("go", tgt, True)
            return ("wait", 1)
        if not in_safe:
            tgt = self._safe_spot(pos)
            if tgt != pos and tgt in self.walk:
                return ("go", tgt)
        return ("wait", 10)

    def _command(self, o, obs, pos, in_fire, carrying):
        if o[0] == "home":
            h = obs.get("home") or {}
            cells = h.get("cells_away")
            if cells is None:
                cells = self.hd.get(pos)
            self.pending_home = (cells, carrying)
            if in_fire or self.force_fire or h.get("cells_away") is None:
                return ("home", True)
            return ("home",)
        k = o[1]
        rec = None
        for r in obs.get("items", []):
            if r.get("id") == k:
                rec = r
                break
        if rec is not None and rec.get("cells_away") is None:
            return ("get", k, True)
        return ("get", k)
```

# How the previous program scored in each validation room (the reflex's score in the same room beside it)

{
 "program": "fastenough/research/fire/results/tasks/compiled_more/people/policy_round1.py",
 "rooms": {
  "110": {
   "reflex": 0.5116,
   "score": 0.4651,
   "ticks": 374,
   "health": 100.0,
   "died": false,
   "decisions": 26,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00188,
   "slowest_decision": 0.00386,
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
    "wait 10 [episode over]"
   ]
  },
  "111": {
   "reflex": 0.625,
   "score": 0.4375,
   "ticks": 268,
   "health": 70.0,
   "died": false,
   "decisions": 11,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00162,
   "slowest_decision": 0.00325,
   "commands": [
    "get 2",
    "get 6",
    "get 5",
    "get 7",
    "home",
    "get 0",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "112": {
   "reflex": 0.5,
   "score": 0.95,
   "ticks": 462,
   "health": 100.0,
   "died": false,
   "decisions": 14,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.0046,
   "slowest_decision": 0.0097,
   "commands": [
    "get 4",
    "get 7",
    "home",
    "get 8",
    "home",
    "get 2",
    "get 3",
    "home",
    "get 6",
    "home",
    "get 1",
    "home",
    "get 5",
    "home"
   ]
  },
  "113": {
   "reflex": 0.0,
   "score": 0.4694,
   "ticks": 229,
   "health": 86.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00141,
   "slowest_decision": 0.00277,
   "commands": [
    "get 6",
    "home",
    "get 2",
    "home",
    "get 3",
    "home",
    "get 5",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "114": {
   "reflex": 0.0,
   "score": 0.4872,
   "ticks": 296,
   "health": 38.0,
   "died": false,
   "decisions": 22,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00174,
   "slowest_decision": 0.00601,
   "commands": [
    "get 7",
    "get 4",
    "get 5",
    "get 6",
    "home",
    "get 1",
    "home",
    "get 0",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (9, 12) True",
    "wait 10",
    "go (10, 12) True",
    "wait 10",
    "go (11, 12) True",
    "wait 10",
    "go (12, 12) True",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "115": {
   "reflex": 0.0,
   "score": 0.2326,
   "ticks": 301,
   "health": 82.0,
   "died": false,
   "decisions": 29,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.0014,
   "slowest_decision": 0.00227,
   "commands": [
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
    "go (13, 11) True",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (14, 11) True",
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
   "reflex": 0.6875,
   "score": 0.7083,
   "ticks": 360,
   "health": 100.0,
   "died": false,
   "decisions": 26,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00168,
   "slowest_decision": 0.00595,
   "commands": [
    "get 6",
    "get 5",
    "get 7",
    "get 0",
    "get 3",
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
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10 [episode over]"
   ]
  },
  "117": {
   "reflex": 0.6944,
   "score": 0.6667,
   "ticks": 262,
   "health": 100.0,
   "died": false,
   "decisions": 12,
   "illegal": 0,
   "raised": 0,
   "failed": 0,
   "seconds_per_decision": 0.00479,
   "slowest_decision": 0.01001,
   "commands": [
    "get 7",
    "get 3",
    "get 2",
    "get 0",
    "get 4",
    "home",
    "get 5",
    "home",
    "get 6",
    "home",
    "get 1",
    "home"
   ]
  },
  "118": {
   "reflex": 0.0,
   "score": 0.2059,
   "ticks": 395,
   "health": 100.0,
   "died": false,
   "decisions": 35,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.002,
   "slowest_decision": 0.00364,
   "commands": [
    "get 0",
    "home",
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
   "reflex": 0.0,
   "score": 0.35,
   "ticks": 281,
   "health": 84.0,
   "died": false,
   "decisions": 22,
   "illegal": 0,
   "raised": 0,
   "failed": 1,
   "seconds_per_decision": 0.00131,
   "slowest_decision": 0.00272,
   "commands": [
    "get 6",
    "get 0",
    "get 2",
    "home",
    "get 7",
    "home",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "wait 10",
    "go (10, 12) True",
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
 "mean": 0.4973,
 "deaths": 0,
 "illegal": 0,
 "raised": 0,
 "seconds_per_decision": 0.00224,
 "slowest_decision": 0.01001,
 "reflex_mean": 0.3019,
 "gap_to_reflex": 0.1954,
 "gap_interval": [
  0.053,
  0.3317
 ],
 "ahead_level_behind": [
  7,
  0,
  3
 ]
}

# The task

The program will play the people task (section 6 of the API). Use what it adds.

# Task

Write the next program. Keep what worked and fix what the recorded outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode ended, health lost, time spent standing or walking for little). Return the whole module in one ```python block.