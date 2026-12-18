# People walking through the room: the text a language model would read

**DRAFT ON PAPER, Dec 18, written on Della without CR; nothing is wired into code; every sentence is for CR to check against the rules before anything is built.**

This is the maze task with people in the aisles (CR's doc, idea 5; the 3D file calls it CR's task 14). It is NOT the fire room's "people" task, where a person lies on the floor and is brought out.

Written Fri Dec 18, 2026, 12:30 EST, in `~/fastenough_wt_release` (branch `della-release-prep`), from a read-only look at the grid version in `~/fastenough_wt_maze3d` (`fastenough/tasks/maze/people.py`, `fastenough/tasks/maze/people_rooms.py`, `fastenough/tasks/maze/people_walk.py`, `fastenough/design/people_grid.py`, `fastenough/design/people_view.py`, `fastenough/design/people_players.py`) and at the fire room's text (`fastenough/tasks/fire/text.py`, `fastenough/tasks/fire/interface.py`) and one saved game of the fire room (`~/fastenough_wt_seven/fastenough/research/fire/results/firelab_sim/jev_paused_people/games/room_000_model.jsonl`). The shape copies the fire room's. No model was run. Room 0 was observed at tick 0, not played; rooms 100 to 149 were not touched. No file was written by the Python snippet that printed room 0.

## 1. The task, as the model would be told it (the opening paragraph)

In CR's words (`llm_notes/WHAT_IS_HAPPENING.md`, line 92): "the robot fetches eight items in the maze while six pickers walk the same narrow aisles, stop at two or three shelves each for a few seconds, and leave. The robot never walks into a person. If a person walks into the robot, that costs 2 points. How long each stop takes is hidden."

Draft of the paragraph the model reads:

> You control a robot in a stockroom: a maze of aisles one cell wide with dead-end bays, and a safe strip along the left wall with two doors into the aisles. Eight items lie on shelf places at the ends of bays. Six people work the same aisles. Each comes in by a staff door on the far side at a tick you are told, walks a shortest way to each stop on their list in turn, stands at each stop for a pick of 20 to 60 ticks (you are told the range, not the length, until the pick is over), walks to their exit door and leaves. People walk one cell every 6 ticks and never enter the safe strip. Nothing a person does depends on you. You never walk into a person: a step into a cell where a person is, or will be when you arrive, is not started; the robot stands 2 ticks and tries again, inside your command, for as long as it takes. A person can walk into you: each time one steps into your cell, 2 points come off your score; the person squeezes past and the run goes on. Nobody steps aside. Walking takes 4 ticks per cell. A pick takes 10 ticks standing on the item's cell. Your bag holds 3. An item counts the moment you step onto any strip cell with it in your bag. One tick is 0.1 s. The run ends at tick 500 and never earlier. Your score is the value brought to the strip, less 2 for each contact, not below 0, over the value of all the items. A command runs to its end and is never interrupted.

## 2. Worked example: room 0 at tick 0, built by hand

Room 0 of `make_room(0)` (`fastenough/tasks/maze/people_rooms.py`, line 122), default settings: layout `one_ring` (12 by 9), six people, roster shown. The numbers below were read from `people_view.observe` on the starting state and from the maze's `walk` table (a read-only snippet; nothing written). The pick lengths were not printed and are not in this file.

The room: the robot starts at (0, 3) on the strip. All eight items are on the floor: item 0 at (5, 5) worth 1; 1 at (7, 6) worth 3; 2 at (3, 4) worth 1; 3 at (6, 2) worth 2; 4 at (4, 3) worth 1; 5 at (8, 4) worth 2; 6 at (8, 2) worth 2; 7 at (6, 4) worth 1. The value of everything is 13. Doors (0, 1) and (0, 7); staff doors (10, 1) and (10, 7); ring corners (2, 1), (10, 1), (10, 7), (2, 7). Two people are in the room at tick 0, both standing on the staff door (10, 7); four more come in at ticks 207, 238, 289 and 326.

Draft of the text:

```
You control a robot in a stockroom. [the paragraph of section 1]

Time: tick 0; at most 500 ticks are left (one tick is 0.1 s).
You: cell (0, 3), on the safe strip. Your nearest door is (0, 1), 2 cells away.
Bag: empty, 3 places. Brought to the strip so far: 0 of 13. Contacts so far: 0 (each costs 2).
Costs: walking 4 ticks per cell, a pick 10 ticks. People walk 6 ticks per cell. A pick by a person lasts 20 to
  60 ticks. When your next cell is taken, or will be when you arrive, you stand 2 ticks and try again.

People (6 in all; the roster is known from the start):
  person 0: in the room, at (10, 7); came in by (10, 7) at tick 0; stops (4, 3), (9, 7), (6, 4) in that order;
    leaves by (10, 7); no pick under way, none finished
  person 1: in the room, at (10, 7); came in by (10, 7) at tick 0; stops (2, 2), (6, 2); leaves by (10, 1);
    no pick under way, none finished
  person 2: not in yet; comes in by (10, 1) at tick 207; stops (7, 6), (3, 4); leaves by (10, 7)
  person 3: not in yet; comes in by (10, 1) at tick 238; stops (4, 3), (6, 4), (8, 4); leaves by (10, 1)
  person 4: not in yet; comes in by (10, 1) at tick 289; stops (3, 4), (5, 5); leaves by (10, 7)
  person 5: not in yet; comes in by (10, 1) at tick 326; stops (8, 2), (3, 4); leaves by (10, 1)
People take the shortest way between stops; of two equally short ways the first of north, east, south, west.
Two people may stand on one cell.

Items on the floor:
  item 0 at (5, 5): worth 1; 11 cells away, 54 ticks to walk there and pick it if nobody is in the way
  item 1 at (7, 6): worth 3; 12 cells away, 58 ticks if nobody is in the way; a stop of person 2
  item 2 at (3, 4): worth 1; 8 cells away, 42 ticks if nobody is in the way; a stop of persons 2, 4 and 5
  item 3 at (6, 2): worth 2; 9 cells away, 46 ticks if nobody is in the way; a stop of person 1
  item 4 at (4, 3): worth 1; 8 cells away, 42 ticks if nobody is in the way; a stop of persons 0 and 3
  item 5 at (8, 4): worth 2; 17 cells away, 78 ticks if nobody is in the way; a stop of person 3
  item 6 at (8, 2): worth 2; 11 cells away, 54 ticks if nobody is in the way; a stop of person 5
  item 7 at (6, 4): worth 1; 19 cells away, 86 ticks if nobody is in the way; a stop of persons 0 and 3
Doors: (0, 1), 2 cells away (8 ticks); (0, 7), 4 cells away (16 ticks).
Ring corners: (2, 1) 4 cells; (10, 1) 12, a staff door; (10, 7) 14, a staff door; (2, 7) 6.

What you did so far:
  nothing yet

Map (the number on the left is the row; row 0 is the top row; columns run 0 to 11 left to right; # shelf,
. aisle, S safe strip, R you, P a person (two stand on (10, 7)), a digit is that item):
0 ############
1 S..........#
2 S#.#.#3#6#.#
3 R#.#4#####.#
4 S#.2##7.5..#
5 S#.##0####.#
6 S#.##.#1##.#
7 S.........P#
8 ############
```

Once a person is picking, their line would say "picking at (x, y) for n ticks so far (a pick lasts 20 to 60)"; once they walk on, "picks finished: 37 ticks" (`people_view.py`, lines 4 to 7 and 33 to 41). With the roster hidden (`roster_shown=False`, not the default) persons 2 to 5 would not appear, nor the words "6 in all", and the ids would be given in order of coming in (`people_view.py` lines 10 to 14).

## 3. The lettered menu for that state

The grid version's command set is `fetch`, `home`, `go`, `wait` (`fastenough/design/people_grid.py`, lines 8 to 12). The menu below is the one the 3D room's `PeopleSession.menu` lists (`fastenough/tasks/maze/people.py`, lines 255 to 259), which is `random_play`'s set (`people_players.py`, lines 172 to 176): fetch each item on the floor while the bag has room, home by each door, go to each ring corner but the robot's own cell, wait 10 ticks. 15 options, A to O. The order is the code's: item number order for "fetch" (the fire room's is by value; section 5).

```
Options:
A. fetch item 0 (worth 1; 54 ticks to walk there and pick it if nobody is in the way)
B. fetch item 1 (worth 3; 58 ticks if nobody is in the way; person 2 will stop there)
C. fetch item 2 (worth 1; 42 ticks if nobody is in the way; persons 2, 4 and 5 will stop there)
D. fetch item 3 (worth 2; 46 ticks if nobody is in the way; person 1 will stop there)
E. fetch item 4 (worth 1; 42 ticks if nobody is in the way; persons 0 and 3 will stop there)
F. fetch item 5 (worth 2; 78 ticks if nobody is in the way; person 3 will stop there)
G. fetch item 6 (worth 2; 54 ticks if nobody is in the way; person 5 will stop there)
H. fetch item 7 (worth 1; 86 ticks if nobody is in the way; persons 0 and 3 will stop there)
I. go home by door (0, 1) (8 ticks, along the strip)
J. go home by door (0, 7) (16 ticks, along the strip)
K. go to ring corner (2, 1) (16 ticks if nobody is in the way)
L. go to ring corner (10, 1) (48 ticks if nobody is in the way; a staff door)
M. go to ring corner (10, 7) (56 ticks if nobody is in the way; a staff door; two people stand there now)
N. go to ring corner (2, 7) (24 ticks if nobody is in the way)
O. wait 10 ticks
```

## 4. Every number in the text, and the rule it comes from

| Number | Rule | Where |
|---|---|---|
| one tick is 0.1 s; 10 ticks = 1 second | the task's clock | `fastenough/design/people_grid.py` lines 5 to 6 |
| 500 ticks, the run; it never ends early | `run_ticks` | `people_grid.py` lines 35, 59 and 88 |
| 4 ticks per cell | `robot_ticks` | `people_grid.py` lines 35 and 85 |
| pick 10 ticks | `pick_ticks` | `people_grid.py` lines 35, 57 and 86 |
| people 6 ticks per cell | `person_ticks` | `people_grid.py` lines 35 and 87 |
| a pick by a person 20 to 60 ticks, each length as likely | `pick_range`, `pick_step` 1 | `people_grid.py` lines 19 to 21, 91 and 98 |
| 6 people | `people=6` default; levels 2, 4, 6, 8 | `people_grid.py` line 15; `fastenough/tasks/maze/people_rooms.py` lines 78 and 122 |
| 2 points per contact | `contact_cost` | `people_grid.py` lines 18 and 90 |
| the robot stands 2 ticks and tries again | `wait_ticks` | `people_grid.py` lines 28, 43 to 46 and 89 |
| it looks at the next cell now and on the tick it would arrive | `look_ahead` 0 | `people_grid.py` lines 29 to 31 and 97 |
| nobody steps aside | `step_aside=False` | `people_grid.py` lines 32 to 34, 39 to 42 and 99 |
| a contact is a person stepping into the robot's cell; the person squeezes past | | `people_grid.py` lines 49 to 52 |
| a step in on the very tick the robot leaves is a contact | `tie_in_time="contact"` | `people_grid.py` lines 26 to 27 and 96 |
| a cell a person leaves on the tick the robot starts is free | `first="people"` | `people_grid.py` lines 24 to 25 and 95 |
| people never enter the strip; two may share a cell | | `people_grid.py` lines 50 to 51; `fastenough/tasks/maze/people_walk.py` lines 8 to 9 and 18 to 19 |
| people take the shortest way; ties by north, east, south, west | `people_tie="NESW"`, shown | `people_grid.py` lines 23 and 94 |
| bag 3 | | `people_grid.py` line 84 |
| items count the moment the robot steps onto a strip cell | | `people_grid.py` lines 55 to 56 and 192 to 193 |
| score = value on the strip less 2 a contact, not below 0, over 13 | | `people_grid.py` lines 60 to 61 and 205 to 212 |
| the first two people come in at tick 0; the others at a tick drawn evenly from 60 to 340 | `entry_tick` | `people_rooms.py` lines 111 to 119 |
| 2 or 3 stops each, from the eight item cells and four aisle stops | | `people_rooms.py` lines 141 to 146 and 154 to 162 |
| staff doors (10, 1) and (10, 7); ring corners (2, 1), (10, 1), (10, 7), (2, 7) | `places` | `people_walk.py` lines 21 to 28; `people_rooms.py` lines 14 to 15 |
| values 1, 3, 1, 2, 1, 2, 2, 1; 13 in all | maze room 0's values | `people_rooms.py` lines 4 to 6 and 151 to 152; `fastenough/tasks/maze/rooms.py` line 115 |
| walks 11, 12, 8, 9, 8, 17, 11, 19 cells to the items; 2 and 4 to the doors; 4, 12, 14, 6 to the corners | shortest way over aisles and strip, with no person in the way | `fastenough/tasks/maze/map.py` line 31 (`walk`) |
| wait 10 ticks in the menu | the paper's "wait 1 s" | `people_players.py` lines 35 and 50; `people.py` line 259 |
| what is shown of a person | `PERSON_KEYS` | `people_view.py` lines 22 and 33 to 41 |

## 5. Open questions for CR

1. **Is the roster shown?** Default `roster_shown=True`: every person is shown from tick 0 with entry tick, entry door, stops and exit door (`people_grid.py` lines 16 to 17). The draft shows the roster. With the roster hidden the search program's lead was not shown on 3 rooms (`WHAT_IS_HAPPENING.md` line 106). The text changes a lot with the answer: six person lines against two.
2. **Are the walking ticks told as "if nobody is in the way"?** The observation gives no walk times; the draft works them out from the map, without built-in waits. The real time can be longer by any number of 2-tick waits, and a walk can stand behind a person until the run ends (`people_grid.py` line 45). Tell the clear-path ticks with the warning, or no ticks?
3. **Is "a stop of person k" told on each item line?** It is read off the roster, so it is in the observation. It is also the first half of the reflex rule's count. Tell, or leave to the model?
4. **Is the people's tie rule told?** `people_tie` is in the observation and the file says it is shown "so a person's way can be counted from their list" (`people_grid.py` line 23). The draft tells it in one sentence.
5. **Is the contact rule told in full?** The draft says "a step into your cell"; it leaves out `tie_in_time` and `first` (who moves first on a shared tick). Tell them?
6. **Order of the menu.** The code lists items in number order; the fire room by value. Which?
7. **Should the menu offer "go to a staff door" where two people stand?** M above does. The code offers every corner but the robot's own cell (`people.py` line 258).
8. **Six people, or another level?** 6 is the default; 4 is easy for everyone, 8 is a level (`people_rooms.py` line 78). The text would say the number.
9. **How a person's pick is reported while under way.** The observation gives "picking_for" (ticks so far) and "picks_done". The draft's wording is in section 2's last paragraph. CR's doc says the length is revealed when the person walks on (`people_view.py` line 6).
10. **Rows counted from the top**, as in the maze; the fire room's map is the other way up.
11. **Does the map mark the staff doors and ring corners?** The draft does not; it names them in the text.
12. **Contacts in the history.** After a command the history line would need "n contacts during it". The grid's `do` returns the count, not the ticks of each contact. Say "2 contacts" only?

## Decided without CR, to review

Every wording choice above is one. In particular: the paragraph's sentences and their order; "if nobody is in the way" on every walk; "a stop of person k" on every item; telling the people's tie rule; the roster line's shape; "P" for a person with a note on the shared cell; "go home by door" for the code's `home`; "ring corner" kept as the code's name.

## Not verified

- No text was produced by code: the example was typed by hand from the printed observation and table.
- The 3D room (`fastenough/tasks/maze/people.py`) was not run; its `PeopleSession.menu` was read, not run.
- The two people's stops were read from the printed roster; the pick lengths were not printed and nothing hidden is in this file.
