# The hidden room (code name cupboard): the text a language model would read

**DRAFT ON PAPER, Dec 18, written on Della without CR; nothing is wired into code; every sentence is for CR to check against the rules before anything is built.**

Written Fri Dec 18, 2026, 12:25 EST, in `~/fastenough_wt_release` (branch `della-release-prep`), from a read-only look at the grid version in `~/fastenough_wt_maze3d` (`fastenough/tasks/maze/cupboard.py`, `fastenough/tasks/maze/cupboard_rooms.py`, `fastenough/design/cupboard_grid.py`, `fastenough/design/cupboard_players.py`, `fastenough/design/cupboard_belief.py`) and at the fire room's text (`fastenough/tasks/fire/text.py`, `fastenough/tasks/fire/interface.py`) and one saved game of the fire room (`~/fastenough_wt_seven/fastenough/research/fire/results/firelab_sim/jev_paused_people/games/room_000_model.jsonl`). The shape copies the fire room's. No model was run. Room 0 was observed at tick 0, not played; rooms 100 to 149 were not touched. No file was written by the Python snippet that printed room 0.

## 1. The task, as the model would be told it (the opening paragraph)

In CR's words (`llm_notes/WHAT_IS_HAPPENING.md`, line 124): "the maze, but every item sits in a closed cupboard. Yesterday's list says what each cupboard held. Some aisles were emptied overnight. The robot has to open a cupboard to see what is left, and one look tells it something about the other cupboards in that aisle." And her doc's own line, quoted in the review (line 136): "thinking cannot replace looking."

Draft of the paragraph the model reads:

> You control a robot in a stockroom: a maze of aisles one cell wide with dead-end bays, and a safe strip along the left wall with two doors into the aisles. Eight closed cupboards stand at the ends of bays. Yesterday's list says what each held and what it is worth. Overnight another shift worked some aisles: each aisle was worked with chance 0.5; a cupboard in a worked aisle still holds its item with chance 0.2, a cupboard in an aisle not worked with chance 0.9. You cannot see inside a closed cupboard. To open one you stand on its cell for 10 ticks; then you see whether the item is there. To take the item you stand there 10 more ticks. What one cupboard holds tells you something about the others in its aisle. A slow cart follows you: every 5 ticks it moves one cell along a shortest way toward you; it never enters the safe strip, and while you are on the strip it goes to the aisle cell in front of your nearest door and stands there. If the cart and you are ever on one cell, the run is over and everything in your bag is lost. Walking takes 4 ticks per cell. Your bag holds 3; a full bag stops a take, not an opening. An item counts the moment you step onto any strip cell with it in your bag. One tick is 0.1 s. The run ends at tick 500. Your score is the value brought to the strip over the value really left in the room, which you do not know. A command runs to its end and is never interrupted.

Under the other clock (`clock="short_run"`, not the default) the two cart sentences go and "tick 500" becomes "tick 300".

## 2. Worked example: room 0 at tick 0, built by hand

Room 0 of `make_room(0)` (`fastenough/tasks/maze/cupboard_rooms.py`, line 124), default settings: layout `one_ring` (12 by 9), cart at 5 ticks a cell, chances 0.5, 0.2, 0.9. It stands in the shelves and start cells of maze room 0. The numbers below were read from `cupboard_grid.observe` on the starting state, from `cupboard_players.options`, from `cupboard_belief.full_chances` and from the maze's `walk` and `roll` tables (a read-only snippet; nothing written). What the cupboards really hold was not printed and is not in this file.

The room: the robot starts at (0, 3) on the strip. The cart starts at (10, 4). Yesterday's list: cupboard 0 at (5, 5) listed 1; 1 at (7, 6) listed 3; 2 at (3, 4) listed 1; 3 at (6, 2) listed 2; 4 at (4, 3) listed 1; 5 at (8, 4) listed 2; 6 at (8, 2) listed 2; 7 at (6, 4) listed 1. Listed in all: 13. Four aisles (zones): row 1 holds cupboards 3, 4, 6; row 7 holds 0, 1; column 2 holds 2 alone; column 10 holds 5, 7. Before any look, every closed cupboard holds its item with chance 0.55.

Draft of the text:

```
You control a robot in a stockroom. [the paragraph of section 1]

Time: tick 0; at most 500 ticks are left (one tick is 0.1 s).
You: cell (0, 3), on the safe strip. Your nearest door is (0, 1), 2 cells away.
Bag: empty, 3 places. Brought to the strip so far: 0. Listed in all: 13; how much is really there you do not know.
Cart: at (10, 4). It moves one cell every 5 ticks toward you, along the aisles only, and settles ties by chance.
  While you stand on the strip it heads for (1, 1), the aisle cell in front of your nearest door: 12 cells,
  about 60 ticks.
Costs: walking 4 ticks per cell, opening a cupboard 10 ticks, taking its item 10 ticks.
Chances: an aisle was worked overnight with chance 0.5; a cupboard in a worked aisle holds its item with
  chance 0.2, in an aisle not worked with chance 0.9. Nothing opened yet, so each closed cupboard holds its item
  with chance 0.55.

Yesterday's list (all cupboards closed):
  aisle "row 1":
    cupboard 3 at (6, 2): listed 2; 9 cells away, 46 ticks to walk there and open it; the cart is 8 cells from it
    cupboard 4 at (4, 3): listed 1; 8 cells away, 42 ticks to walk there and open it; the cart is 11 cells from it
    cupboard 6 at (8, 2): listed 2; 11 cells away, 54 ticks to walk there and open it; the cart is 6 cells from it
  aisle "row 7":
    cupboard 0 at (5, 5): listed 1; 11 cells away, 54 ticks to walk there and open it; the cart is 10 cells from it
    cupboard 1 at (7, 6): listed 3; 12 cells away, 58 ticks to walk there and open it; the cart is 7 cells from it
  aisle "column 2":
    cupboard 2 at (3, 4): listed 1; 8 cells away, 42 ticks to walk there and open it; the cart is 15 cells from it
  aisle "column 10":
    cupboard 5 at (8, 4): listed 2; 17 cells away, 78 ticks to walk there and open it; the cart is 2 cells from it
    cupboard 7 at (6, 4): listed 1; 19 cells away, 86 ticks to walk there and open it; the cart is 4 cells from it
Opened so far: none.
Doors: (0, 1), 2 cells away (8 ticks); (0, 7), 4 cells away (16 ticks).
Junctions: (2, 1) 4 cells; (4, 1) 6; (6, 1) 8; (8, 1) 10; (2, 4) 7; (10, 4) 15, the cart stands there; (2, 7) 6;
  (5, 7) 9; (7, 7) 11.

What you did so far:
  nothing yet

Map (the number on the left is the row; row 0 is the top row; columns run 0 to 11 left to right; # shelf,
. aisle, S safe strip, R you, C the cart, a digit is that closed cupboard):
0 ############
1 S..........#
2 S#.#.#3#6#.#
3 R#.#4#####.#
4 S#.2##7.5.C#
5 S#.##0####.#
6 S#.##.#1##.#
7 S..........#
8 ############
```

After an opening the text would carry, for that cupboard, "OPENED: its item is inside, worth v; take it in 10 ticks" or "OPENED: empty", and the chances line would be worked out again from what was found (`cupboard_belief.py`, lines 3 to 15: one cupboard of an aisle found empty takes the others in that aisle to 0.28; one found full takes them to 0.77).

## 3. The lettered menu for that state

The grid version's command set is `open`, `take`, `home`, `go`, `wait` (`fastenough/design/cupboard_grid.py`, lines 9 to 14). The menu below is the one `cupboard_players.options` lists (lines 116 to 123) and the 3D room's `CupboardSession.menu` repeats (`fastenough/tasks/maze/cupboard.py`, lines 209 to 214): open each closed cupboard, take from each opened cupboard whose item is inside while the bag has room, home by each door, go to each junction, wait 10 ticks. At tick 0 nothing is open, so no "take" is offered. 20 options, A to T. The order is the code's: cupboard number order for "open".

```
Options:
A. open cupboard 0 (listed 1, holds it with chance 0.55; 54 ticks to walk there and open it; the cart is 10 cells from it)
B. open cupboard 1 (listed 3, holds it with chance 0.55; 58 ticks to walk there and open it; the cart is 7 cells from it)
C. open cupboard 2 (listed 1, holds it with chance 0.55; 42 ticks to walk there and open it; the cart is 15 cells from it)
D. open cupboard 3 (listed 2, holds it with chance 0.55; 46 ticks to walk there and open it; the cart is 8 cells from it)
E. open cupboard 4 (listed 1, holds it with chance 0.55; 42 ticks to walk there and open it; the cart is 11 cells from it)
F. open cupboard 5 (listed 2, holds it with chance 0.55; 78 ticks to walk there and open it; the cart is 2 cells from it)
G. open cupboard 6 (listed 2, holds it with chance 0.55; 54 ticks to walk there and open it; the cart is 6 cells from it)
H. open cupboard 7 (listed 1, holds it with chance 0.55; 86 ticks to walk there and open it; the cart is 4 cells from it)
I. go home by door (0, 1) (8 ticks, along the strip)
J. go home by door (0, 7) (16 ticks, along the strip)
K. go to junction (2, 1) (16 ticks)
L. go to junction (4, 1) (24 ticks)
M. go to junction (6, 1) (32 ticks)
N. go to junction (8, 1) (40 ticks)
O. go to junction (2, 4) (28 ticks)
P. go to junction (10, 4) (60 ticks; the cart stands there now)
Q. go to junction (2, 7) (24 ticks)
R. go to junction (5, 7) (36 ticks)
S. go to junction (7, 7) (44 ticks)
T. wait 10 ticks
```

Once cupboard k is open with its item inside, a line "take the item in cupboard k (worth v; n ticks to walk there and take it)" is added, and k's "open" line goes.

## 4. Every number in the text, and the rule it comes from

| Number | Rule | Where |
|---|---|---|
| one tick is 0.1 s; 10 ticks = 1 second | the task's clock | `fastenough/design/cupboard_grid.py` line 7 |
| 500 ticks under the cart clock; 300 with no cart | `CLOCKS` | `cupboard_grid.py` lines 17 to 19 and 49 |
| 4 ticks per cell | `robot_ticks` | `cupboard_grid.py` lines 21 and 68 |
| open 10 ticks | `open_ticks` | `cupboard_grid.py` lines 21 and 69 |
| take 10 ticks | `pick_ticks` | `cupboard_grid.py` lines 21 and 70 |
| the robot stands on the cupboard's own cell to open and to take | | `cupboard_grid.py` line 26 |
| cart 5 ticks a cell | `follower_ticks` default here (the maze's is 6) | `cupboard_grid.py` lines 20 and 67 |
| chances 0.5, 0.2, 0.9 | `CHANCES`; the robot is told them | `cupboard_grid.py` lines 22 to 23 and 50 |
| 0.55 before any look; 0.28 after one empty; 0.77 after one full | the belief rule | `fastenough/design/cupboard_belief.py` lines 3 to 15 |
| bag 3; a full bag stops a take and not an opening | | `cupboard_grid.py` lines 27 to 28 and 66 |
| opening twice is refused; take refused for a closed, empty or emptied cupboard | | `cupboard_grid.py` lines 27 to 28 |
| an opening cut short shows nothing | | `cupboard_grid.py` line 34 |
| items count the moment the robot steps onto a strip cell; caught means the bag is lost and the run ends | the maze's rules | `cupboard_grid.py` lines 30 to 33 |
| score over the value really in the room | | `cupboard_grid.py` lines 35 and 231 to 235 |
| four aisles (zones): row 1, row 7, column 2, column 10 | the straight aisle a bay opens onto | `fastenough/tasks/maze/cupboard_rooms.py` lines 11 to 17 and 99 to 110 (`zone_of`) |
| listed values 1, 3, 1, 2, 1, 2, 2, 1; 13 in all | the maze room's values | `cupboard_rooms.py` lines 155 to 158; `fastenough/tasks/maze/rooms.py` line 115 |
| what the cupboards hold | a stream of its own, `draw_fill` | `cupboard_rooms.py` lines 112 to 122 and 157; HIDDEN, not printed |
| the cart's start (10, 4), the robot's (0, 3) | maze room 0's | `cupboard_rooms.py` lines 155 to 158; `rooms.py` lines 178 to 180 |
| walks 11, 12, 8, 9, 8, 17, 11, 19 cells to the cupboards; 2 and 4 to the doors; 4 to 15 to the junctions | shortest way over aisles and strip | `fastenough/tasks/maze/map.py` line 31 (`walk`) |
| the cart's 10, 7, 15, 8, 11, 2, 6, 4 cells to the cupboards and 12 to (1, 1) | shortest way over aisles only | `map.py` line 32 (`roll`) |
| wait 10 ticks in the menu | `options` | `cupboard_players.py` line 123 |
| the menu's shape | `options`, `CupboardSession.menu` | `cupboard_players.py` lines 116 to 123; `cupboard.py` lines 209 to 214 |

## 5. Open questions for CR

1. **Are the hidden things named?** The observation never holds what a closed cupboard holds or which aisles were worked (`cupboard_grid.py` lines 37 to 38). The draft names each closed cupboard by its listed item and value and says "you cannot see inside". Should the text also say "the room does not even store which aisles were worked"?
2. **Is the chance per cupboard told?** The observation holds the three chances, not the 0.55. The draft works out 0.55 (and 0.28, 0.77 after looks) by the belief rule in `cupboard_belief.py`, which is the fair simple rule's own count. Telling it gives the model the reflex rule's arithmetic for free. Tell the three chances only, or the worked-out chance too?
3. **Is the listed total told, and is the model told that the score's denominator is unknown to it?** The draft says "Listed in all: 13; how much is really there you do not know."
4. **Is the cart's clock told?** As for the maze: `follower_ticks` (5), `follower_offset`, `tie`, `first` are in the observation under "rules". The draft tells the speed and that ties are by chance.
5. **Which clock?** The default is the cart at 5 ticks. The paper's own play was `short_run` (no cart, 300 ticks). CR's Dec 8 question "go on with it or leave it as it is" is still open (`WHAT_IS_HAPPENING.md` line 46). The draft describes the default.
6. **The grouping by aisle.** The draft groups the list by aisle (zone) because the observation gives `zones`. The fire room lists items flat. Group, or list flat with the aisle named on each line?
7. **Should the menu offer "go to the cart's cell"?** `options` offers every junction but the robot's own (`cupboard_players.py` line 123). P above walks straight at the cart.
8. **"home" takes a door here, and the strip is already under the robot.** At tick 0 the robot is on the strip, so I and J only move it along the strip. The fire room's "home" means "walk to the strip and bank". Should the text call these "walk along the strip to door (x, y)" while on the strip?
9. **Rows counted from the top**, as in the maze; the fire room's map is the other way up.
10. **Exact ticks or "about".** Exact for the robot's walks; "about" for the cart.
11. **Whether a cupboard once opened is drawn differently on the map** (for instance a lower-case letter for "opened and empty"). Not drafted.

## Decided without CR, to review

Every wording choice above is one. In particular: the paragraph's sentences and their order; "aisle" for the code's "zone"; telling 0.55 on every line; grouping the list by aisle; telling the cart's heading cell and distances; the note on P; "go home by door" for the code's `home`.

## Not verified

- No text was produced by code: the example was typed by hand from the printed observation and tables.
- The 3D room of the hidden room (`fastenough/tasks/maze/cupboard.py`) was not run; its `CupboardSession.menu` was read, not run.
- The 0.28 and 0.77 are the belief file's own hand numbers (its lines 11 to 15), not recomputed here.
