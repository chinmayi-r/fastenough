# The falling object (code name bench): the text a language model would read

**DRAFT ON PAPER, Dec 18, written on Della without CR; nothing is wired into code; every sentence is for CR to check against the rules before anything is built.**

Written Fri Dec 18, 2026, 12:15 EST, in `~/fastenough_wt_release` (branch `della-release-prep`), from a read-only look at the grid version in `~/fastenough_wt_grid3d` (`fastenough/tasks/bench/rules.py`, `fastenough/tasks/bench/rooms.py`, `fastenough/design/bench_grid.py`, `fastenough/design/bench_players.py`, `fastenough/tasks/bench/skills.py`) and at the fire room's text (`fastenough/tasks/fire/text.py`, `fastenough/tasks/fire/interface.py`) and one saved game of the fire room (`~/fastenough_wt_seven/fastenough/research/fire/results/firelab_sim/jev_paused_people/games/room_000_model.jsonl`). The shape copies the fire room's: an opening paragraph, the state in numbers, the items, what was done so far, a map with a key, a lettered menu. No model was run. No file was written by the Python snippet that printed room 0.

What the fire room does that this draft copies: every item with its true worth and how far it is; every command with what it will cost in ticks; the whole history; a small map; nothing in the text that is not in the observation dictionary (`fastenough/tasks/fire/text.py`, lines 1 to 6).

## 1. The task, as the model would be told it (the opening paragraph)

In CR's words (`llm_notes/WHAT_IS_HAPPENING.md`, line 176): "flasks stand on a shaking lab bench. Each will tip at a moment the robot sees only as a range, for example 'between second 12 and second 22'. When a flask starts to wobble, the robot has one second: it must be standing under it and start its grab within half a second. Plain items lie on the floor and need fetching too."

Draft of the paragraph the model reads:

> You control a robot in a lab room. A bench runs along the top wall and flasks stand on it. Each flask will start to wobble at a tick you are not told, inside a range you are told; it wobbles for 10 ticks and is then gone. To catch a flask you stand on the floor cell under it and grab; a grab takes 5 ticks and must end while the flask still wobbles, so it must start within 5 ticks of the wobble's start. A flask grabbed before it wobbles is ruined: it is worth nothing and still fills a place in your bag. Plain items lie on the floor and never change; a pick takes 10 ticks. Your bag holds 3. Carry what you hold to the safe strip (column 0) and put the bag down with "home"; only what is put down on the strip counts, and putting the bag down takes no time. Walking takes 4 ticks per cell. One tick is 0.1 s. The run ends at tick 500. Your score is the value put down on the strip over the value of everything in the room. Nothing else in the room moves.

What this paragraph leaves out on purpose, because it is a switch and not a rule yet (see section 5): under today's default a "fetch" of a flask stands under it and grabs by itself when the wobble starts (`auto_grab`), so the model does not have to be fast. With that default the paragraph would need one more sentence: "If you give 'fetch' on a flask, the robot walks under it, stands there, and grabs by itself the moment it wobbles."

## 2. Worked example: room 0 at tick 0, built by hand

Room 0 of `make_room(0)` (`fastenough/tasks/bench/rooms.py`, line 166), default settings. The numbers below were read from `bench_grid.observe` on the starting state and from `rooms.nearest` and `rooms.ways` for the walks (a read-only snippet; nothing written).

The room: 14 columns by 8 rows. Row 0 is the bench. Column 0, rows 1 to 6, is the safe strip. One inner wall, 4 cells long, on row 4 at columns 8 to 11. The robot starts at (0, 3) on the strip. Five flasks on the bench (items 0 to 4), five plain items on the floor (items 5 to 9). The value of everything is 25.

Draft of the text:

```
You control a robot in a lab room. [the paragraph of section 1]

Time: tick 0; at most 500 ticks are left (one tick is 0.1 s).
You: cell (0, 3), on the safe strip.
Bag: empty, 3 places. Put down on the strip so far: 0 of 25.
Costs: walking 4 ticks per cell, a grab 5 ticks, a pick 10 ticks, putting the bag down 0 ticks. A grab must end
while the flask wobbles (the wobble lasts 10 ticks), so it must start no later than 5 ticks after the wobble
starts. A flask grabbed before its wobble is ruined. A command that changes nothing costs 1 tick.

Flasks on the bench (none is wobbling now):
  flask 0 at (1, 0): worth 4; its wobble starts between tick 181 and tick 296; you grab it from (1, 1),
    3 cells away, 12 ticks to walk there
  flask 1 at (2, 0): worth 2; wobble between tick 203 and 336; from (2, 1), 4 cells, 16 ticks
  flask 2 at (3, 0): worth 5; wobble between tick 131 and 231; from (3, 1), 5 cells, 20 ticks
  flask 3 at (4, 0): worth 4; wobble between tick 184 and 289; from (4, 1), 6 cells, 24 ticks
  flask 4 at (10, 0): worth 4; wobble between tick 98 and 223; from (10, 1), 12 cells, 48 ticks

Items on the floor:
  item 5 at (6, 4): worth 1; 7 cells away, 38 ticks to walk there and pick it
  item 6 at (7, 4): worth 1; 8 cells away, 42 ticks to walk there and pick it
  item 7 at (7, 1): worth 2; 9 cells away, 46 ticks to walk there and pick it
  item 8 at (12, 2): worth 1; 13 cells away, 62 ticks to walk there and pick it
  item 9 at (1, 1): worth 1; 3 cells away, 22 ticks to walk there and pick it
Safe strip (column 0, rows 1 to 6): you are on it.

What you did so far:
  nothing yet

Map (the number on the left is the row; row 0 is the top row and is the bench; columns run 0 to 13 left to
right; # wall, S safe strip, . floor, R you, a digit is that item: 0 to 4 are the flasks on the bench, 5 to 9
the plain items on the floor):
0 #0123#####4###
1 S9.....7.....#
2 S...........8#
3 R............#
4 S.....56####.#
5 S............#
6 S............#
7 ##############
```

Two things to notice in this room, for CR: item 9 lies on (1, 1), which is also the cell you grab flask 0 from; and flask 4 stands alone on the far side of the inner wall.

## 3. The lettered menu for that state

The grid version's command set is `fetch`, `grab`, `go`, `home`, `wait` (`fastenough/design/bench_grid.py`, lines 30 to 36). The menu below is the one the bench's own `Session.menu` lists (`fastenough/tasks/bench/skills.py`, lines 167 to 176): fetch each item still there while the bag has room, grab each flask, go to each cell an item is taken from and to the strip, home when the bag holds something, wait one tick. At tick 0 the bag is empty, so "home" is not offered, and the nearest strip cell is the robot's own cell, so no "go" to the strip is offered. 25 options, A to Y. The order is the code's: item number order, not value order (the fire room orders by value; see section 5).

```
Options:
A. fetch flask 0 (worth 4; 12 ticks to walk under it, then stand there until it wobbles and grab it)
B. fetch flask 1 (worth 2; 16 ticks to walk under it, then stand there until it wobbles and grab it)
C. fetch flask 2 (worth 5; 20 ticks to walk under it, then stand there until it wobbles and grab it)
D. fetch flask 3 (worth 4; 24 ticks to walk under it, then stand there until it wobbles and grab it)
E. fetch flask 4 (worth 4; 48 ticks to walk under it, then stand there until it wobbles and grab it)
F. fetch item 5 (worth 1; 38 ticks to walk there and pick it)
G. fetch item 6 (worth 1; 42 ticks to walk there and pick it)
H. fetch item 7 (worth 2; 46 ticks to walk there and pick it)
I. fetch item 8 (worth 1; 62 ticks to walk there and pick it)
J. fetch item 9 (worth 1; 22 ticks to walk there and pick it)
K. grab flask 0 now (walk 12 ticks, then grab at once, 5 ticks; it is not wobbling, so this ruins it)
L. grab flask 1 now (walk 16 ticks, then grab at once, 5 ticks; it is not wobbling, so this ruins it)
M. grab flask 2 now (walk 20 ticks, then grab at once, 5 ticks; it is not wobbling, so this ruins it)
N. grab flask 3 now (walk 24 ticks, then grab at once, 5 ticks; it is not wobbling, so this ruins it)
O. grab flask 4 now (walk 48 ticks, then grab at once, 5 ticks; it is not wobbling, so this ruins it)
P. go to (1, 1), under flask 0 (12 ticks)
Q. go to (2, 1), under flask 1 (16 ticks)
R. go to (3, 1), under flask 2 (20 ticks)
S. go to (4, 1), under flask 3 (24 ticks)
T. go to (10, 1), under flask 4 (48 ticks)
U. go to (6, 4), where item 5 lies (28 ticks)
V. go to (7, 4), where item 6 lies (32 ticks)
W. go to (7, 1), where item 7 lies (36 ticks)
X. go to (12, 2), where item 8 lies (52 ticks)
Y. wait 1 tick
```

The wording of lines A to E is for the default `auto_grab=True`. With `auto_grab=False` a "fetch" of a flask only walks under it, and lines A to E would read "walk under flask k (12 ticks); once there you are asked every tick, and you catch it only by giving 'grab' yourself". The wording "it is not wobbling, so this ruins it" in K to O is a fact of the rules at this tick (`fastenough/tasks/bench/rules.py`, lines 14 to 15); whether the menu should say it is an open question (section 5).

## 4. Every number in the text, and the rule it comes from

| Number | Rule | Where |
|---|---|---|
| one tick is 0.1 s; 10 ticks = 1 second | the task's clock | `fastenough/design/bench_grid.py` line 6 |
| 500 ticks, the run | `end` default | `fastenough/tasks/bench/rooms.py` line 62 |
| 4 ticks per cell | `step` default | `rooms.py` line 60 |
| grab 5 ticks | `grab` default | `rooms.py` line 57 |
| pick 10 ticks | `pick` default | `rooms.py` line 61 |
| wobble 10 ticks | `wobble` default | `rooms.py` line 56 |
| grab must start within 5 ticks of the wobble's start | wobble start + wobble - grab | `fastenough/tasks/bench/rules.py` lines 12 to 13; `bench_grid.py` line 158 |
| a flask grabbed early is ruined and fills a bag place | `take_early=False`; RUINED counts in `carried` | `rules.py` lines 14 to 15 and 18; `rooms.py` line 55 |
| bag 3 places | `bag` default | `rooms.py` line 59 |
| putting the bag down takes 0 ticks, strip only | put_down | `rules.py` line 17; `bench_grid.py` lines 39 to 40 |
| a command that changes nothing costs 1 tick | advance | `bench_grid.py` lines 44 and 168 to 171 |
| grab from the cell under the flask, 0 cells to the side | `reach` default 0 | `rooms.py` line 58 |
| the robot stands under a fetched flask and grabs by itself | `auto_grab=True` default | `rooms.py` line 64; `bench_grid.py` lines 20 to 24 |
| 14 by 8 room; row 0 the bench; column 0 the strip, rows 1 to 6 | size, strip | `rooms.py` lines 53, 189, 196 |
| one wall of 4 cells on row 4 | 1 or 2 walls of 2 to 4 cells, along a row | `rooms.py` lines 192 to 195 |
| flask values 4, 2, 5, 4, 4 | drawn 2 to 5 | `rooms.py` line 211 |
| range starts 181, 131, 184, 98 | drawn 50 to 260 | `rooms.py` line 211 |
| range start 203 of flask 1 | flasks 0 and 1 stand on neighbouring cells (a "close" room); the right one's range starts inside the first half of the left one's | `rooms.py` lines 200 to 204 and 213 to 216 |
| range widths 115, 133, 100, 105, 125 | drawn evenly between 80 and 140 | `rooms.py` lines 166 and 212 |
| a range is cut at tick 400 | end - 100 | `rooms.py` line 209 (room 0 has no range that reaches it) |
| plain item values 1, 1, 2, 1, 1 | drawn 1 or 2 | `rooms.py` line 219 |
| value of everything 25 | `total` | `rooms.py` lines 73 to 75; in the observation as "total" |
| walks 3, 4, 5, 6, 12, 7, 8, 9, 13, 3 cells | shortest way over the floor | `rooms.py` lines 83 to 99 (`ways`, `nearest`) |
| score = value on the strip over all value | | `rules.py` lines 107 to 109; `bench_grid.py` line 192 |
| wait 1 tick in the menu | `Session.menu` | `fastenough/tasks/bench/skills.py` line 176 |

The wobble's true start is drawn evenly inside the shown range (`rooms.py` lines 111 to 114) from a stream the player never sees; the text says only "between tick lo and tick hi".

## 5. Open questions for CR

1. **Which grab rule does the text describe?** Default today: `auto_grab=True`, so "fetch" stands under the flask and grabs by itself, and no player has to be fast (the review of Dec 8, `WHAT_IS_HAPPENING.md` line 192). CR's three choices from Dec 8 (which version, whether fetch may grab by itself, whether two flasks tipping together are made common) are still open (`STEPS_NEW_TASKS.md` line 218). The paragraph in section 1 and lines A to E change with the answer.
2. **Which version?** `take_early=False` (a flask can only be caught as it tips) is the default and is what this draft describes. The doc's own wording (`take_early=True`) would drop the sentence about ruined flasks and change A to E to "walk under it and grab at once".
3. **Should the menu offer "grab" on a flask that is not wobbling?** The code offers it (`skills.py` line 171) and it ruins the flask. The fire room offers nothing that is sure to lose. Options: keep it with the warning as drafted; keep it without the warning; drop it from the menu until the flask wobbles.
4. **Order of the menu.** The bench code lists items in number order. The fire room lists by value, highest first. Which?
5. **Is the hidden start told as a range only, or also as "drawn evenly inside it"?** The observation holds the range only. The fire room's timed text tells the model how sure the range is ("the true time is inside the range about x % of the time"). Here the truth is always inside.
6. **Does the text say the wobble has not started, or does it say nothing until one starts?** The observation holds `since` (the tick a wobble began) once it begins. The draft says "none is wobbling now" and, once one wobbles, would say "flask k is WOBBLING since tick t; a grab must start by tick t + 5".
7. **Rows counted from the top.** The bench's drawing has row 0 at the top (the bench) and the fire room's map has the highest row at the top with rows counted up to the north. The draft keeps the bench's own convention. Flip it, or keep it?
8. **Is "go" worth offering at all?** Nine "go" lines make the menu long (25 options). The fire room has no "go" in its menu. The short rule uses "go" to stand under a flask early and then waits 1 tick at a time (`bench_players.py` lines 217 to 220). Keep, cut, or offer only "go under flask k"?
9. **Exact ticks or "about".** On the grid every walk is exact, so the draft gives exact ticks. The fire room says "about" because the 3D room can differ. Which word?
10. **Whether to tell the model that two flasks on neighbouring cells can tip together** so that only one can be caught (`rooms.py` lines 156 to 163). Room 0 has flasks 0 to 3 on neighbouring columns 1 to 4.
11. **Whether to list the ruined flasks in the bag** ("in the bag, flask 2: ruined, worth 0") as the fire room lists items in the bag.
12. **The wait length.** The bench's menu offers "wait 1 tick" (the player is asked every tick under the bench). Every other task's menu offers "wait 10 ticks". A model paying for each call would be asked 500 times a run if it waited this way.

## Decided without CR, to review

Every wording choice above is one. In particular: the paragraph's sentences and their order; "put down" for the bench's `home` (the fire room says "bank"); showing the stand cell for each flask; the warning in lines K to O; exact ticks, not "about"; "on the safe strip" in the You line instead of the fire room's health line (the bench has no health); the two "things to notice" in section 2.

## Not verified

- No text was produced by code: the example was typed by hand from the printed observation. A typing slip is possible.
- The 3D room of the falling object (`fastenough/tasks/bench/env3d.py`) was not run and its menu was not compared with the grid's.
- Whether every option in section 3 is legal at tick 0 was read from `legal` (`bench_grid.py` lines 98 to 114), not run.
