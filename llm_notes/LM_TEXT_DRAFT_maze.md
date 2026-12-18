# The maze (the follower in the maze): the text a language model would read

**DRAFT ON PAPER, Dec 18, written on Della without CR; nothing is wired into code; every sentence is for CR to check against the rules before anything is built.**

Written Fri Dec 18, 2026, 12:20 EST, in `~/fastenough_wt_release` (branch `della-release-prep`), from a read-only look at the grid version in `~/fastenough_wt_maze3d` (`fastenough/tasks/maze/rules.py`, `fastenough/tasks/maze/rooms.py`, `fastenough/tasks/maze/map.py`, `fastenough/design/maze_grid.py`, `fastenough/design/maze_players.py`, `fastenough/tasks/maze/skills.py`) and at the fire room's text (`fastenough/tasks/fire/text.py`, `fastenough/tasks/fire/interface.py`) and one saved game of the fire room (`~/fastenough_wt_seven/fastenough/research/fire/results/firelab_sim/jev_paused_people/games/room_000_model.jsonl`). The shape copies the fire room's. No model was run. No file was written by the Python snippet that printed room 0.

## 1. The task, as the model would be told it (the opening paragraph)

In CR's and Tom's words (`llm_notes/WHAT_IS_HAPPENING.md`, line 229): "A stockroom robot fetches items from narrow aisles with dead ends. A slow heavy cart follows the robot by the shortest way. If the cart reaches the robot, the run is over. New items are called for during the run." And CR's own summary of what it measures (line 36): "count where the cart will be, and choose where to think".

Draft of the paragraph the model reads:

> You control a robot in a stockroom: a maze of aisles one cell wide, with dead-end bays, and a safe strip along the left wall with two doors into the aisles. Items lie on shelf places at the ends of bays. Some are there from the start; others are called during the run and appear on a shelf place only then; you are told how many calls are still to come and nothing else about them. A slow cart follows you: every 6 ticks it moves one cell along a shortest way toward you. It never enters the safe strip; while you are on the strip it goes to the aisle cell in front of your nearest door and stands there. If the cart and you are ever on one cell, the run is over and everything in your bag is lost. Walking takes 4 ticks per cell. A pick takes 10 ticks standing on the item's cell. Your bag holds 3. An item counts the moment you step onto any strip cell with it in your bag. One tick is 0.1 s. The run ends at tick 500. Your score is the value brought to the strip over the value of all the room's items. A command runs to its end and is never interrupted; you are asked again only then.

## 2. Worked example: room 0 at tick 0, built by hand

Room 0 of `make_room(0)` (`fastenough/tasks/maze/rooms.py`, line 141), default settings: layout `one_ring` (12 columns by 9 rows), cart at 6 ticks a cell, ties random, contact ends the run. The numbers below were read from `maze_grid.observe` on the starting state and from the maze's `walk` and `roll` tables (a read-only snippet; nothing written).

The room: the robot starts at (0, 3) on the strip. The cart starts at (10, 4), a junction on the far side. Four items are on the floor now: item 3 at (6, 2) worth 2, item 5 at (8, 4) worth 2, item 0 at (5, 5) worth 1, item 7 at (6, 4) worth 1. Four more will be called (items 1, 2, 4 and 6; the model is told only "4 calls to come"). The doors are (0, 1) and (0, 7). Eight shelf places: (6, 2), (8, 2), (4, 3), (3, 4), (6, 4), (8, 4), (5, 5), (7, 6).

Draft of the text:

```
You control a robot in a stockroom. [the paragraph of section 1]

Time: tick 0; at most 500 ticks are left (one tick is 0.1 s).
You: cell (0, 3), on the safe strip. Your nearest door is (0, 1), 2 cells away.
Bag: empty, 3 places. Brought to the strip so far: 0.
Cart: at (10, 4). It moves one cell every 6 ticks toward you, along the aisles only, and settles ties by chance.
  While you stand on the strip it heads for (1, 1), the aisle cell in front of your nearest door: 12 cells, so
  about 72 ticks.
Costs: walking 4 ticks per cell, a pick 10 ticks.
Calls: 4 more items will be called during the run, each on one of the empty shelf places. You are not told
  when or which.

Items on the floor:
  item 3 at (6, 2): worth 2; 9 cells away, 46 ticks to walk there and pick it; the cart is 8 cells from it
  item 5 at (8, 4): worth 2; 17 cells away, 78 ticks to walk there and pick it; the cart is 2 cells from it
  item 0 at (5, 5): worth 1; 11 cells away, 54 ticks to walk there and pick it; the cart is 10 cells from it
  item 7 at (6, 4): worth 1; 19 cells away, 86 ticks to walk there and pick it; the cart is 4 cells from it
Empty shelf places (a call can put an item there): (8, 2), (4, 3), (3, 4), (7, 6).
Doors: (0, 1), 2 cells away (8 ticks); (0, 7), 4 cells away (16 ticks).
Junctions: (2, 1) 4 cells; (4, 1) 6; (6, 1) 8; (8, 1) 10; (2, 4) 7; (10, 4) 15, the cart stands there; (2, 7) 6;
  (5, 7) 9; (7, 7) 11.

What you did so far:
  nothing yet

Map (the number on the left is the row; row 0 is the top row; columns run 0 to 11 left to right; # shelf,
. aisle, o an empty shelf place, S safe strip, R you, C the cart, a digit is that item):
0 ############
1 S..........#
2 S#.#.#3#o#.#
3 R#.#o#####.#
4 S#.o##7.5.C#
5 S#.##0####.#
6 S#.##.#o##.#
7 S..........#
8 ############
```

## 3. The lettered menu for that state

The grid version's command set is `go`, `fetch`, `wait` (`fastenough/design/maze_grid.py`, lines 8 to 11). The menu below is the one the maze's own `Session.menu` lists (`fastenough/tasks/maze/skills.py`, lines 121 to 127): fetch each item on the floor, most valuable first, while the bag has room; go to each junction and door but the robot's own cell; wait 10 ticks. 16 options, A to P.

```
Options:
A. fetch item 3 (worth 2; 46 ticks to walk there and pick it; the cart is 8 cells from it now)
B. fetch item 5 (worth 2; 78 ticks to walk there and pick it; the cart is 2 cells from it now)
C. fetch item 0 (worth 1; 54 ticks to walk there and pick it; the cart is 10 cells from it now)
D. fetch item 7 (worth 1; 86 ticks to walk there and pick it; the cart is 4 cells from it now)
E. go to junction (2, 1) (16 ticks)
F. go to junction (4, 1) (24 ticks)
G. go to junction (6, 1) (32 ticks)
H. go to junction (8, 1) (40 ticks)
I. go to junction (2, 4) (28 ticks)
J. go to junction (10, 4) (60 ticks; the cart stands there now)
K. go to junction (2, 7) (24 ticks)
L. go to junction (5, 7) (36 ticks)
M. go to junction (7, 7) (44 ticks)
N. go to door (0, 1) (8 ticks, along the strip)
O. go to door (0, 7) (16 ticks, along the strip)
P. wait 10 ticks
```

The order of A to D is the code's: by value, then by item number. The menu offers "go to (10, 4)" although the cart stands there now; the code does not take it out (section 5).

## 4. Every number in the text, and the rule it comes from

| Number | Rule | Where |
|---|---|---|
| one tick is 0.1 s; 10 ticks = 1 second | the task's clock | `fastenough/design/maze_grid.py` line 6 |
| 500 ticks, the run | `run_ticks` default | `maze_grid.py` line 63; `fastenough/tasks/maze/rooms.py` line 42 |
| 4 ticks per cell | `robot_ticks` default | `maze_grid.py` line 61 |
| pick 10 ticks, standing on the item's cell | `pick_ticks` | `maze_grid.py` lines 35 and 62 |
| cart 6 ticks a cell | `follower_ticks` default | `maze_grid.py` line 60 (5 in the stored result with the largest lead, `WHAT_IS_HAPPENING.md` lines 52 and 142 to 157) |
| cart steps on every tick t > 0 where t - 0 divides by 6 | `follower_offset` 0 | `maze_grid.py` lines 28 and 112 |
| the cart never enters the strip; on the strip it goes to the front of the nearest door and stands | | `maze_grid.py` lines 31 to 32; `map.py` lines 33 and 38 (`front`, `nearest_doors`) |
| caught: run over, bag lost, strip's items count | `contact="ends"` | `maze_grid.py` lines 23 and 177 to 178 |
| ties settled by chance | `tie="random"` | `maze_grid.py` lines 14 to 20 and 64 |
| the cart steps first on a tick both step | `first="follower"` | `maze_grid.py` lines 21 to 22 and 65 |
| bag 3 places | `bag` default | `maze_grid.py` line 59 |
| items count the moment the robot steps onto a strip cell | | `maze_grid.py` lines 33 and 171 |
| a step or pick that would end after tick 500 is not made | | `maze_grid.py` lines 33 to 34 and 120 to 121 |
| 4 calls to come | `called=4` default; call n at tick 50 n moved up to 10 ticks either way | `rooms.py` lines 141 and 182 to 183; in the observation as "calls_left" |
| values 2, 2, 1, 1 on the floor; 13 in all | the eight values 3, 2, 2, 2, 1, 1, 1, 1 shuffled | `rooms.py` lines 115 and 174 to 176 |
| walks 9, 17, 11, 19 cells to the items; 2 and 4 to the doors; 4 to 15 to the junctions | shortest way over aisles and strip | `map.py` lines 31 and 44 to 53 (`walk`) |
| the cart's 8, 2, 10, 4 cells to the items and 12 to (1, 1) | shortest way over aisles only | `map.py` line 32 (`roll`) |
| the cart starts at (10, 4) | one of the 3 junctions farthest from the doors | `rooms.py` lines 179 to 180 (`to_doors`, `cart`) |
| the robot starts at (0, 3) | a strip cell | `rooms.py` line 178 |
| 12 by 9 room, layout `one_ring` | room number modulo 5 picks the layout | `rooms.py` lines 61 to 70 and 171 |
| map legend # . o S | | `map.py` lines 3 to 6 |
| wait 10 ticks in the menu | `Session.menu` | `fastenough/tasks/maze/skills.py` line 127 |
| score = value on the strip over all value | | `maze_grid.py` lines 37 and 220 to 223 |

## 5. Open questions for CR

1. **Is the cart's clock told?** The observation holds `follower_ticks` (6), `follower_offset` (0), `tie` ("random") and `first` ("follower") under "rules" (`maze_grid.py` line 193). The draft tells the speed and that ties are by chance, and leaves out who steps first on a shared tick. Tell all four, the speed only, or none?
2. **Is the cart's distance told?** The observation holds the cart's cell and the map, not a distance. The draft works out "12 cells to (1, 1)" and "the cart is 8 cells from item 3" from the map. The fire room's text only repeats numbers that the observation holds. Should the text count for the model, or leave the counting to it?
3. **Is the total value told?** The observation has no total (`maze_grid.observe`, lines 186 to 193), so the draft says "Brought to the strip so far: 0" without "of 13". The eight values are always 3, 2, 2, 2, 1, 1, 1, 1 (`rooms.py` line 115), so the total is a rule. Tell "of 13"?
4. **The calls.** The observation says how many calls are still to come and nothing else (`maze_grid.py` lines 185 and 191). The draft says "each on one of the empty shelf places" and lists them. Say that, or only the count? Say "about every 5 seconds from second 5" (`rooms.py` line 156), which is the room maker's rule and is not in the observation?
5. **Should the menu offer "go to the cart's cell"?** `Session.menu` offers every junction but the robot's own cell (`skills.py` line 126), so J above walks straight at the cart. Keep it with the note, or take it out?
6. **The cart's speed CR has not chosen.** 6 ticks is the default; 5 ticks is where the stored lead is largest and was "found by looking" (`WHAT_IS_HAPPENING.md` line 52). The text would read "every 5 ticks" under that setting. The draft uses the default.
7. **Rows counted from the top.** The maze's drawing has row 0 at the top; the fire room's map has the highest row at the top. The draft keeps the maze's convention.
8. **Exact ticks or "about".** On the grid every walk is exact, so the draft gives exact ticks for the robot; for the cart it says "about 72 ticks" because the cart's first step is at tick 6, not at tick 0. The fire room says "about" everywhere.
9. **What the text says after being caught.** The run is over, so no text follows. Should the last line of the history say "caught at (x, y) at tick t, the bag was lost"?
10. **"blocked" under `contact="blocks"`** (not the default) would need a line in the history: "the cart was in the way; the command ended at (x, y)". Not drafted.
11. **Name of the cart.** CR's notes say "cart" and "follower"; the code says "follower". The draft says "cart" throughout.

## Decided without CR, to review

Every wording choice above is one. In particular: the paragraph's sentences and their order; "brought to the strip" for the maze's `home` (the fire room says "bank"); telling the cart's heading cell (1, 1) and its distance; listing the empty shelf places and the junctions with their walks; "the cart is n cells from it" on each item line and menu line; the note on J; the words "stockroom" and "cart".

## Not verified

- No text was produced by code: the example was typed by hand from the printed observation and tables.
- The 3D room of the maze (`fastenough/tasks/maze/env.py`) was not run; its `Session.menu` was read, not run.
- Whether the cart's "about 72 ticks" is right to the tick depends on ties, which are random; the 12 cells is a table lookup, the ticks are 12 times 6.
