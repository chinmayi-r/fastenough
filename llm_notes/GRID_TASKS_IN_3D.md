# The four grid-only tasks in the 3D room: fit report

Written Dec 18, 2026 by a helper (a copy of Claude), in the working copy `G:\iw-thinking-fast\grid-tasks-3d` (branch `grid-tasks-3d`, local, not pushed). Unchecked by CR.

**Who asked and why.** CR, Dec 18: "also another agent to build 3d fot the 12 13 14 15 left", and earlier: "the point of this dataset is 3d no? can be applied to robot not grid right?" Tasks 12 to 15 on her list are the maze, the falling object, people walking and the hidden room. They exist only as grid versions. This file says what stands between each of them and the 3D room. It was written before any code, as the brief ordered.

**The short answer.** None of the four fits the 3D room as it is. The cause is one number: a grid square is walked in 4 ticks, which in the 3D room is $0.2$ m, and the robot's base is $0.51$ m by $0.55$ m. Every task has at least one place where the robot must stand or pass with a wall less than one square away. So each task needs a decision by CR before its 3D room can be built. The falling object needs the smallest one. Nothing was decided here.

## Words

- **3D room:** the lab's simulator ("kinder", with pybullet behind it), in which the eleven built tasks run. Code: `fastenough/tasks/fire/env.py`.
- **Grid version:** a task played on a board of squares with no simulator. The four tasks here are grid versions only. Code: `fastenough/design/`.
- **Tick:** a tenth of a second. One step of the 3D room is one tick (`env.py:88`).
- **Square (or cell):** one place on the board. A cell is (column, row), rows counted from the top in the four tasks.
- **Base:** the robot's body on wheels. It slides without turning. A pick is "magic": the robot stands near the item for some ticks and has it (`PLAN.md` D7).
- **Strip:** the safe area where items count.
- **Reflex rule:** the simple fixed rule. **Planner:** a search told no future. **Cheat planner:** a search told the future.
- **Stored scores:** the 50-room results of the grid versions in `fastenough/design/results/`. They exist for the maze and the falling object only. People walking and the hidden room have been played on rooms 0 to 2 only.
- **The standard:** for the eleven built tasks the grid version and the 3D room give the same score and the same tick count in every stored room. A 3D version of a new task has to meet that, room by room.

## 1. The 3D room, as measured today

Read from code, and probed in the simulator on Dec 18 (section 9 says how).

- **Floor.** $3.2$ m by $3.0$ m, from $x=-1.5$ to $1.7$ and $y=-1.5$ to $1.5$, cut into $16 \times 15$ cells of $0.2$ m (`fire.py:31-35`). These are the real lab's floor bounds (`fire.py:31`, from prpl-tidybot's config).
- **Furniture.** The lab's cabinets and counter stand along the far side, from $y \approx 1.2$ up. More furniture stands beyond the floor at $x \geq 1.88$. Toward $-x$ and $-y$ the simulator has nothing: no wall, no body (probe: every part of the lab that comes within $0.4$ m of the floor lies at $y \geq 1.18$ or at $x \geq 1.62$). So the room has no outer walls. The fire room adds a "fence": a move that takes the base's centre off the floor grid is refused (`env.py:354-358`).
- **Base.** Measured: $0.51$ m along $x$, $0.55$ m along $y$, $0.37$ m high. It does not turn.
- **How wide an aisle it needs.** Measured with two walls and kinder's own collision check: an aisle running along $x$ needs $0.55$ m of free width or more ($0.54$ collides). An aisle running along $y$ needs $0.51$ m or more ($0.50$ collides). In a $0.60$ m aisle the base drove $0.8$ m in 16 ticks with no move refused.
- **Where the base may stand today.** Only on a cell with no wall or furniture cell among the 8 around it (`env.py:276-287`). That leaves $0.025$ m between the base and a wall. 161 of the 240 cells pass.
- **Speed.** At most $0.05$ m a tick, so $0.5$ m/s and 4 ticks for a $0.2$ m cell (`env.py:90`, `env.py:185`). Probed: a move of $0.15$ m asked in one tick moved $0.05$ m. The number is one setting of the room (`max_base_step`). Kinder's own limit without that setting is $0.4$ m a step (`kindergarden/src/kinder/envs/kinematic3d/base_env.py:82`).
- **What the simulator does.** It is kinematic: each step it moves the base (and the arm) and takes the move back if the base then touches a body on its list (`base_env.py:521-585`, `:796-816`). Nothing else moves by itself. There is no moving-obstacle class anywhere in kinder (searched the package). In the eleven tasks everything that changes (fire, water, the door, items) is kept as cells and ticks by a rule file, and the room only draws it. Items, people to bring out and glass are boxes the base passes through (`env.py:100`, `env.py:349-352`).
- **A run.** 500 ticks (`env.py:89`). One step takes about $0.012$ s on the laptop, so a run takes about 6 s.

## 2. What the four tasks share

All four count time the same way: the robot walks one square in 4 ticks, a pick takes 10 ticks, a run is 500 ticks, the bag holds 3 (`maze_grid.py:59-63`, `people_grid.py` Room fields, `cupboard_grid.py` Room fields, `bench_rooms.py:53-62`). **No file says what a square is in metres.** The paper designs say only "0.4 seconds a cell". 4 ticks at the 3D room's speed is $0.2$ m, the fire room's cell. So "a square is $0.2$ m" is what the numbers imply, and nobody wrote it down.

In all four the robot moves from square centre to square centre, and a command (fetch, go, wait) runs to its end. In the 3D room the same walk is the base driven one cell at a time, as `skills.py:130` (`_drive`) does today.

## 3. The maze (task files `maze_*.py`)

**What the grid task assumes.**
- Floor: five drawings. Columns by rows: one_ring $12 \times 9$, two_rings $13 \times 13$, close_doors $13 \times 9$, three_rings $15 \times 9$, deep_bays $14 \times 11$ (`maze_rooms.py:21-73`). Room number modulo 5 picks one.
- Aisles are exactly one square wide. The room maker refuses a drawing with a wider one (`maze_rooms.py:92`, `maze_map.py:119`). Shelves are whole squares.
- Robot: 4 ticks a square. Pick: 10 ticks standing on the item's own square. Items count the moment the robot steps onto a strip square (`maze_grid.py:171`).
- What else moves: one cart. It takes one step toward the robot every 6 ticks by default, 5 in the stored result with the largest lead (`maze_grid.py:60`, `maze_follower.py:62-76`). It jumps from square to square: it has no in-between. Four of the eight items appear during the run.
- What ends the run: the cart and the robot on one square, or tick 500 (`maze_grid.py:98`). The bag is then lost (`maze_grid.py:178`).
- Score: value on the strip over the value of all items, 13 (`maze_grid.py:220`).

**What does not fit, with numbers.**
- At $0.2$ m a square the aisle is $0.2$ m wide and the base needs $0.55$ m. It would stand $0.175$ m inside the shelf on each side.
- The smallest square whose aisle the base fits is $0.6$ m if a shelf fills its square, or $0.4$ m if a shelf is a wall $0.2$ m thick on the middle line of its square (free width $0.6$ m both ways).
- Floor needed, all five drawings: at $0.6$ m from $7.2 \times 5.4$ m to $9.0 \times 5.4$ m and $7.8 \times 7.8$ m. At $0.4$ m with thin shelves from $4.7 \times 3.4$ m to $5.9 \times 3.4$ m and $5.1 \times 5.0$ m. The lab floor is $3.2 \times 3.0$ m. No drawing fits at either size.
- A square of $0.6$ m takes 12 ticks at today's speed, not 4. A square of $0.4$ m takes 8.
- The 3D room has no moving body. The cart has to be added.
- The cart jumps a square at one tick and the base glides. "On one square" has to be judged by squares and ticks, as the grid version does, not by two boxes touching. Otherwise the 3D room and the grid version end runs at different ticks.

## 4. People walking (task files `people_*.py`)

**What the grid task assumes.**
- The maze's five floors, its eight items and the robot's start, room for room (`people_rooms.py:96`). No cart. All items are there from the start.
- Six people by default. Each walks a shortest way to 2 or 3 stops, stands 20 to 60 ticks at each, and leaves. One square in 6 ticks. All of it is fixed before the run and nothing depends on the robot (`people_walk.py:3-6`, `:52-65`).
- A person stands on a square and is then on the next: no in-between (`people_walk.py:9`). Two people may share a square (`people_walk.py:13`).
- The robot does not start a step into a square where a person is or will be. It stands 2 ticks and tries again (`people_grid.py:43`, `:183`).
- A contact: a person steps into the robot's square. "The person squeezes past", 2 points are taken off and the run goes on (`people_grid.py:49`). Nobody steps aside (`people_grid.py:39`).
- Ends at tick 500 only. Score: value on the strip less 2 a contact, not below 0, over 13 (`people_grid.py:205-212`).

**What does not fit.**
- Everything in section 3 about the square and the floor.
- Six moving bodies in place of one.
- A person "squeezes past" the robot in an aisle one square wide. With a $0.55$ m base in a $0.6$ m aisle no solid body can pass. In the 3D room the person's box would slide through the robot's. The rule can be kept as it is (the contact is counted by squares), but what is seen is two bodies passing through each other. The same holds for two people on one square.
- The switch `step_aside` (off today) needs a side square, which a one-square aisle does not have. The file itself says the simulator cannot do it and that it is CR's choice (`people_aside.py:5`).

## 5. The hidden room (task files `cupboard_*.py`)

**What the grid task assumes.**
- The maze's floors, start squares and cart, room for room. Every command is played by the maze's own code (`cupboard_grid.py:30-31`, `:137`). Cart at 5 ticks a square by default (`cupboard_grid.py:67`), or no cart and 300 ticks.
- Eight closed cupboards on the eight item squares. The robot stands on the cupboard's own square, opens it in 10 ticks, and takes what is inside in 10 more (`cupboard_grid.py:26`).
- Score: value on the strip over the value really in the room (`cupboard_grid.py:231`).

**What does not fit.** Exactly what does not fit for the maze. The cupboards themselves need nothing new: a box that shows its content once opened is drawn like an item. The cupboard would be drawn in the shelf beside the bay's end, with the robot on the bay's end square as the rule says.

## 6. The falling object (task files `bench_*.py`)

**What the grid task assumes.**
- Floor: a $14 \times 8$ drawing. The robot walks on columns 0 to 12 and rows 1 to 6: $13 \times 6$ squares. Row 0 is the bench. Column 0 is the strip (`bench_rooms.py:189`, `:196`).
- One or two inner walls, each 2 to 4 squares long and one square thick, along a row (`bench_rooms.py:192-195`).
- Five flasks on the bench. Each starts to wobble at a hidden tick, wobbles 10 ticks and is gone. The robot grabs from the floor square under the flask, in 5 ticks (`bench_grid.py:3-5`, `bench_rooms.py:56-58`). Five plain items on the floor, picked in 10 ticks from their own square.
- Nothing else moves. The run ends at tick 500. Items count only by the command "home" (`bench_grid.py:39`). Score: value on the strip over all value.

**What fits.**
- The floor: $13 \times 6$ squares of $0.2$ m is $2.6 \times 1.2$ m. It lies inside the lab floor.
- Speed and times: 4 ticks a square is today's speed. Pick 10 ticks is today's pick.
- No moving body is needed. A flask is a box that shakes and is then taken away.
- The outer walls can be the fence the fire room already uses.
- Standing "under" a flask: the base's centre on a row 1 square needs the bench's front $0.3$ m away. So the bench's body has to stand one square further back than the drawing shows. The flask is then about $0.4$ m from the base's centre, inside the $0.5$ m of the magic pick. Nothing in the rules changes.

**What does not fit: the inner walls, and only they.**
- The robot walks on the squares right beside an inner wall and round its ends. Its centre is then $0.2$ m from the wall square's middle line. The base reaches $0.275$ m. Even a wall as thin as paper would be hit.
- In the four rooms seen (the example, rooms 0 to 2) 10 to 18 of the 74 to 76 floor squares touch a wall square, and 1 or 2 of the 5 plain items lie on such a square.
- Smaller point: the lab's own counter has about $1.8$ m of open top (9 squares). The drawing's bench is 12 squares. So either the bench is a body made for the task on the open floor, or the rooms are made narrower.

## 7. Ways to make them fit

Chunks are pieces of at most 250 new lines with tests. The counts are rough.

### 7.1 The three maze-based tasks (maze, people walking, hidden room)

They share the floor, so one choice covers all three.

- **Way A. Keep the drawings; a square is $0.6$ m; shelves fill their squares.**
  - Changes: the floor grows to as much as $9.0 \times 7.8$ m and is no longer the lab's floor. It would lie in the empty part of the simulator beside the lab ($-x$, $-y$). The aisle is $0.6$ m with $0.025$ m to spare, the same spare room the fire room has today.
  - Then one of two, for time:
    - **A-fast.** The base moves $0.15$ m a tick ($1.5$ m/s, three times today's). Every rule stays as written in squares and ticks. **The stored grid scores stand**, and the 3D room has to equal them room by room. The cart at 5 ticks a square moves $1.2$ m/s. A person at 6 ticks walks $1.0$ m/s.
    - **A-slow.** The base keeps $0.5$ m/s and every duration is multiplied by 3: 12 ticks a square, pick 30 ticks, run 1,500 ticks, calls three times as far apart. The maze's room maker has this dial (`time_scale`, `maze_rooms.py:101`); people walking and the hidden room do not have it yet. The rules play the same game square for square, but the players' own waits (10, 4 and 2 ticks) and a thinker's thought do not grow (`maze_rooms.py` says so). **The stored scores would have to be measured again** on the grid version: a 50-room run, which needs CR's yes.
  - Code: about 5 chunks for the maze (room with walls and fence; moving boxes; the walk that follows the task's own shortest way; the 3-room check; registration). About 2 more for people walking, 1 to 2 more for the hidden room. A-slow adds 1 small chunk for the missing dial.
- **Way B. Keep the drawings; a square is $0.4$ m; a shelf is a wall $0.2$ m thick.**
  - Changes: floor up to $5.9 \times 3.4$ m or $5.1 \times 5.0$ m, still outside the lab floor. Shelves become thin walls, so "shelves with items on them" are drawn as walls with items hung on them. Time as in A: base at $1.0$ m/s (**scores stand**), or every duration times 2 (**measured again**).
  - Code: as A.
- **Way C. New, smaller mazes that fit the lab floor.**
  - The lab floor holds about $8 \times 6$ squares of $0.4$ m, or $6 \times 4$ of $0.6$ m. The smallest drawing today has $11 \times 7$ squares to walk on. So these are new drawings and new rooms.
  - Changes: the task itself. **No stored score stands.** By the fire order the new rooms go through the grid version first: random play, the reflex rule, the planner, the three conditions. Then the 3D room.
  - Code: 1 chunk for drawings and their checks, the grid runs (need CR's yes), then the chunks of A.
  - Not checked: whether a drawing with a ring, two doors, bays and eight shelf places exists at that size.
- **Way D. Keep everything at $0.2$ m; shelves are lines on the floor, not bodies.**
  - Changes: no rule. **All stored scores stand.** But nothing is narrow: the base hangs $0.175$ m over the "shelves", the cart's box and the base overlap when they are one square apart, and the 3D room shows a board game drawn on a lab floor. It answers "does it run in the simulator" and not "can it be applied to a robot".
  - Code: about 4 chunks for the maze (no wall bodies).

For all four ways the cart and the people are boxes that the room moves, with their positions kept in squares and ticks by the task's own rule file, the way fire is. That part needs no decision (section 8).

### 7.2 The falling object

- **Way E. An inner wall is a marked strip of floor the robot's centre may not enter; it has no body.**
  - Changes: no rule. The rooms, the walks and every tick stay. **The stored scores stand.** What changes is what the thing is: a line (a cable cover, a wet patch), not a wall, and the base hangs over it by up to $0.175$ m.
  - Code: about 3 chunks (room with bench, fence and flasks; the walk and the grab; the 3-room check and registration). No moving body.
- **Way F. An inner wall is a real wall, and the robot keeps one square away from it, as in the fire room.**
  - Changes: the squares beside a wall can no longer be walked (10 to 18 of about 75 in the rooms seen), walks get longer, and a plain item on such a square must be picked from one square away or be moved. **The stored scores do not stand.** The grid version gets a switch and is measured again (needs CR's yes).
  - Code: 1 chunk on the grid version, then as E.
- **Way G. Rooms with no inner walls.**
  - Changes: the rooms. The walls are what makes two walks to the same place differ; without them the floor is an open rectangle. **The stored scores do not stand.**
  - Code: 1 small chunk on the grid version, then as E.
- **Way H. A square is $0.4$ m and a wall is $0.2$ m thick.**
  - Changes: the floor becomes $5.2 \times 2.4$ m, wider than the lab floor, or the rooms are made 8 squares wide (new rooms). The base moves at $1.0$ m/s or every duration doubles. Scores stand only with the faster base on the wide floor.
  - Code: as E.

## 8. What needs no decision and could be built now

- **A floor plan.** One small piece that takes a drawing and a square size and gives each square's centre in metres, the wall boxes, the floor it covers, and whether the measured base fits (the numbers of sections 3 and 6). Every way above needs it, for all four tasks, and it holds no rule of any task.
- **Moving boxes.** A box the room moves along a list of squares and ticks, not on kinder's collision list, with contact judged by squares. The cart and the people need it under ways A to D. The falling object does not.
- **The walk.** Driving the base along the task's own shortest way (`maze_map.py:70`, `bench_rooms.py:102`), since the fire room's walk breaks ties in another order (`skills.py:25`).
- **Drawing** items that appear, cupboards that open, a flask that shakes.
- Not built by this helper beyond the first: the others are needed only once a way is chosen, and the brief allows one shared piece. Section 13 says what was built.

A text and a lettered menu do not fall out of the fire room's `interface.py`: none of the four tasks has one on the grid version either.

## 9. How the numbers were got

- Code read in this working copy at commit ac91c3d. Kinder read at its commit 86c55a4.
- Three short probes in the simulator, laptop on mains, each under 2 minutes, not kept in the repository: the base's size and the lab's parts near the floor; two walls at free widths from $0.20$ to $0.60$ m with kinder's collision check; one drive along a $0.60$ m aisle and one move of $0.15$ m asked in a tick.
- The floor sizes and the wall counts of the bench rooms were counted from `maze_rooms.LAYOUTS` and from `bench_rooms.example_room()` and `make_room(0..2)`. No room was played. No room of people walking or the hidden room was made.

## 10. Which task first

The falling object. It is the only one whose floor fits the lab floor at today's square, speed and times, and it needs no moving body. It has one thing that does not fit (the inner walls) where each maze-based task has three (the square, the floor, the moving bodies).

## 11. Decisions that are CR's

1. **Falling object: what is an inner wall in the 3D room?** A marked strip with no body (way E: nothing changes, scores stand, but it is not a wall). A real wall with one square kept free round it (way F: rooms change, measure again). No inner walls (way G: rooms change). Bigger squares (way H: bigger floor or new rooms, and a faster base or longer times).
2. **Falling object: which bench?** A bench made for the task on the open floor (12 squares long, rooms as stored), or the lab's own counter (about 9 squares, so new rooms).
3. **The three maze-based tasks: where is the maze?** On a floor larger than the lab's with the drawings kept (way A at $0.6$ m, way B at $0.4$ m with thin shelves). On the lab floor with new small mazes (way C: the task is new and starts again on the grid). Or as lines on the lab floor (way D: scores stand, nothing is narrow).
4. **If way A or B: faster base or longer times?** A base at $1.5$ or $1.0$ m/s with every rule and stored score kept. Or today's $0.5$ m/s with every duration times 3 or 2, and the grid version measured again.
5. **People walking: may a person pass through the robot's body?** The rule says the person "squeezes past" and 2 points are lost. In an aisle the width of the base that can only be drawn as one body through another. Keep it, or change the rule (the robot steps aside, or the person stops and blocks). Both changes are rule changes on the grid version first.
6. **The settings each task is still waiting on** (the cart's speed, ties, the cart ends or blocks, the flask's grab) stay switches. The 3D room would follow the room's settings, whatever they are.

## 12. Not verified

- The real base's top speed. Only today's setting ($0.5$ m/s) and kinder's limit ($0.4$ m a step) were read.
- What is beside the real lab's floor toward $-x$ and $-y$. The simulator has nothing there.
- How slow a step gets with 30 to 60 wall bodies on kinder's collision list.
- That a small maze passing `maze_rooms.check` exists for way C.
- The line "the stored scores stand" under ways A-fast, B with the faster base, D and E follows from the rules being unchanged in squares and ticks. It is not a measurement: the 3-room check of a built 3D room is what would show it.
- The wall counts of the falling object come from four rooms.

## 13. Built after this report (Dec 18): the floor plan, and nothing else

Every task needs a decision of CR's first, so no 3D room was built. One shared piece was built, because every way in section 7 needs it and it holds no rule.

```
fastenough/
  tasks/
    grid3d/                          NEW folder
      __init__.py                    NEW (1 line)
      plan.py                        NEW (115 lines)
        BASE_HALF                    half the base, as measured: 0.255 m and 0.275 m
        Plan                         the squares to stand on, the wall squares, the square's size, the wall's thickness
          .centre  .cell_of          square to metres and back
          .boxes                     the walls as boxes, one for each line of wall squares
          .extent  .size  .inside    the floor the board covers, and whether it lies inside given bounds
          .clearance  .fits          the least room between the base and a wall, standing and stepping
          .ticks_a_square            ticks for one square at a given speed
        from_drawing                 a plan from a drawing (the maze's letters by default)
        from_floor                   a plan from a set of floor squares (the falling object)
      tests/
        test_floor_plan.py           NEW (105 lines, 8 tests, 2 of them in the simulator)
  design/
    test_floor_plan_fits.py          NEW (48 lines, 9 tests): the numbers of sections 3 and 6, from the tasks' drawings
llm_notes/
  GRID_TASKS_IN_3D.md                NEW: this file
```

- **Why it is safe.** The square's size and the wall's thickness are arguments with no default, so the file takes no side in any question of section 11. No existing file was changed. It does not import the grid versions, so the rule "tasks know nothing of design" holds (`fastenough/test_layers.py` passes).
- **What the two simulator tests show.** The same turning aisle is put on the lab floor three times through the fire room's own `partitions` setting. Kinder's collision check agrees with the plan on every square: the base stands at $0.6$ m with shelves that fill their squares and at $0.4$ m with shelves $0.2$ m thick, and touches a wall at $0.2$ m. At $0.6$ m the base drives round the corner in 12 ticks a square, as the plan counts.
- **Test command and result** (from the working copy's root, `PYTHONPATH` set to it): `venv_kinder\Scripts\python.exe -m pytest -p no:cacheprovider -q fastenough/tasks/grid3d/tests/test_floor_plan.py fastenough/design/test_floor_plan_fits.py fastenough/test_layers.py` gave 19 passed in about 8 s.
- **No 3-room check was run.** There is no 3D room of any of the four tasks to check against its grid version yet.

### Decided without CR, to review

- The folder name `fastenough/tasks/grid3d/`.
- The base is taken as a box of $0.51 \times 0.55$ m that does not turn (the size measured in the simulator; `env.py:251` has $0.26$ and $0.275$ for the door).
- A thin wall is drawn on the middle line of its square, joined to the next wall square. Another drawing of thin walls (on the edges between squares) would give other floor sizes.
- "The floor a board needs" counts wall squares on the rim. With the fence as the outer wall the rim could be left out. At $0.6$ m each maze would then be $0.6$ m narrower and $1.2$ m shorter (the smallest, one_ring, $6.6 \times 4.2$ m). It still would not fit the lab floor.
- Rows are counted from the top and y grows upward, so a drawing is not mirrored on the floor.
- The three probes of section 9 were scratch scripts and were not kept. The two simulator tests repeat the two that matter.
- The pick of the falling object as the first task (section 10) is a proposal. Nothing was built on it.

## 14. Built on Dec 18 on Della: the maze, the hidden room and people walking in the 3D room

Branch `della-maze-tasks-3d` (worktree `~/fastenough_wt_maze3d`, from `maze-tasks-3d` d45fdea), nine commits, all tests run
on della-vis1 with `~/iw-thinking-fast/pyk310/bin/python`. CR's fixed decisions were followed: an inner wall or shelf is a
marked strip of floor the base's centre may not enter and no solid body; squares stay $0.2$ m; the rules, the rooms and the
stored scores are exactly as they were (`fastenough/design/results/maze_rooms_100/` is untouched; every `*_grid.py` is untouched).

**What was built, file by file (`fastenough/tasks/maze/`, a new package; the fire room's `env.py`, `skills.py` were the pattern).**
- `map.py`, `follower.py`, `rooms.py`, `cupboard_rooms.py`, `people_walk.py`, `people_rooms.py`: moved from `fastenough/design/`
  (git mv, the code unchanged) because the layer `tasks` may not import `design` (`fastenough/test_layers.py`). Each design file
  is now a shim that gives every old name, and `make_room`/`example_room` there still hand back the grid version's own `Room`.
  The three room files carry a copy of the grid version's `Room` dataclass (same fields, same checks).
- `rules.py` (179 lines): the maze's rules one tick at a time, `Chase`: the cart's step every `follower_ticks` (first or after
  the robot as the setting says), arrival on a square, contact (ends or blocks), banking on the strip, the pick's countdown,
  the items' calls. `run_command(game, command, step)` plays a grid command tick by tick through a callback.
- `env.py` (240 lines): `MazeLab3DEnv`, the fire room's lab with the drawing laid at $0.2$ m a square from origin $(-1.4, 1.0)$,
  marked strips as flat grey and green boxes (no collision), the cart and the eight items as boxes moved square to square,
  a move refused when the base's centre would leave the walkable squares (shelves and the fence), a step of 4 ticks a square
  (`max_base_step` $0.05$ m), the magic pick (close the gripper on the item's square, 10 ticks), `reset(seed=n)` builds room n.
- `skills.py` (147 lines): `Skills` with go, fetch, wait exactly as the grid's `maze_grid.do`, `observe()` the grid version's
  dictionary key for key, so every design player (random, reflex rule, planner, fast cart rule, cheat planner) plays the 3D
  room unchanged; `Session` with menu, check, do (an illegal command costs one tick).
- `cupboard.py` (232 lines): the hidden room, `Hidden(Chase)`: open shows in `open_ticks`, take takes in `pick_ticks`, cupboards
  as brown boxes in the shelf square beside the bay's end, lowered when opened, the item shown if inside; skills and session
  with `cupboard_grid.observe` key for key and `cupboard_players.options` as the menu.
- `people.py` (276 lines): people walking, `Walkers`: the people's timelines from `people_walk.Crowd`, the robot's built-in wait
  (2 ticks when the next square is or will be taken), contacts by squares (`crowd.stepped_into`), no cart; six orange person
  boxes moved square to square; skills with `people_view.observe` key for key. `step_aside=True` is refused.
- Runners `fastenough/design/maze_3d.py`, `cupboard_3d.py`, `people_3d.py`: one row per room and player on the grid version
  or with `--simulator` in the 3D room, and `--compare` holding two row files equal on score, ticks, caught (contacts for
  people walking) and every command. `cupboard_3d` and `people_3d` refuse rooms 100 to 199 (never played); `maze_3d` refuses
  150 to 199 (100 to 149 are the stored measured rooms).
- Tests: `fastenough/tasks/maze/tests/` (5 files, 19 tests, 11 of them in the simulator) and `fastenough/design/test_maze_3d.py`,
  `test_cupboard_3d.py`, `test_people_3d.py` (16 tests, 3 in the simulator): the tick rules against the grid version command by command with every
  player on rooms 0 to 2 under several settings, and the 3-room check in the simulator (`-k "not simulator"` skips it).

**Numbers.** 3-room check (rooms 0 to 2, both worlds): maze 15 of 15 rows equal (random, reflex rule, planner, fast cart rule,
cheat planner), hidden room 10 of 10, people walking 10 of 10, on score, ticks, caught and the whole command list.
50-room check (rooms 0 to 49, five players, both worlds, rows in `fastenough/design/results/maze_3d/`): maze at cart 6, 250 of 250
rows equal; maze at cart 5, 250 of 250; hidden room, 250 of 250; people walking, 250 of 250 (`--compare` of each `*_board_rooms_0.csv`
with its `*_sim_rooms_0.csv`). Means on rooms 0 to 49, grid version (the 3D room gives the same): maze cart 6 random 0.005, reflex
rule 0.758, planner 0.812, fast cart rule 0.763, cheat planner 0.834; hidden room 0.000, 0.301, short rule 0.278, 0.532, 0.718;
people walking 0.029, 0.694, 0.711, 0.817, 0.871. The planner's lead over the reflex rule with its 95 % interval, and rooms 50 to
99, are in `llm_notes/checklist/maze.txt`, `cupboard.txt`, `people_walking.txt`. The simulator spent 806 s (maze), 810 s (hidden
room) and 912 s (people walking) stepping 250 runs each: about 3 s a run of 500 ticks on della-vis1; a 50-room run of five
players took 20 to 30 minutes with the planner.

**Added the same afternoon (Della, `maze3d_more`; rows in `fastenough/design/results/maze_3d/`, logs under
`/scratch/gpfs/TSILVER/cr7998/dec18/maze3d_more/`).**
- The planner made to wait (checklist condition 7) for the hidden room and people walking, rooms 0 to 49, grid version, the
  reflex rule beside it: `cupboard_waiting_board_rooms_0.csv`, `people_waiting_board_rooms_0.csv` (400 rows each: the reflex
  rule and the planner at waits 0, 2, 5, 10, 20, 30, 50 ticks). `cupboard_3d --wait N` and `people_3d --wait N` use the thinkers
  the design files already had, mode "stand": the robot gives `("wait", N)` through the grid rules before every plan. For the
  hidden room (`cupboard_thinking.charged`, per plan) a plan is made at the start, after every opening and when the line is used
  up or fails its check, and the planner sees the room as it is when the thought ends; for people walking
  (`people_thinking.charged`, per command, sees start) the planner plans before every command, from what it sees when the
  thought begins, for the moment it ends, counting N ticks before every later command too. At wait 0 both give the stored
  planner's commands in every room (100 of 100 rows equal). Hidden room, planner against the reflex rule's 0.301: 0.532 at 0,
  0.474 at 2, 0.453 at 5, 0.276 at 10 (lead -0.024 [-0.105, 0.055]), 0.075 at 20 (caught in 40 of 50), 0.003 at 30, 0.000
  at 50: below the reflex rule from 10 ticks. People walking, against 0.694: 0.817 at 0, 0.811 at 2, 0.751 at 5, 0.735 at 10,
  0.640 at 20 (lead -0.054 [-0.094, -0.014]), 0.514 at 30, 0.417 at 50: below from 20 ticks.
- The maze at cart 5 on rooms 50 to 99, grid version, the five players: `maze_cart5_board_rooms_50.csv`. Planner minus reflex
  rule +0.226 [0.188, 0.265], ahead 47, behind 0, tied 3 (reflex rule 0.418, planner 0.645, fast cart rule 0.552, cheat
  planner 0.677); at cart 6 on the same rooms +0.098 [0.066, 0.131]; rooms 0 to 49: +0.240 at cart 5, +0.054 at cart 6.
  The default cart speed (6) was not changed anywhere.
- Search steps (condition 8): `maze_search.STEPS`, `cupboard_search.STEPS`, `people_search.STEPS` (a `maze_search.Steps`):
  one step is one command played forward in one imagined copy of the rules inside `plan` (one call of the grid version's `do`
  there; every guessed filling or future counts). The runners reset it per run and write `plans`, `steps_max` (the largest
  single plan) and `steps_total`; a `wait` column was added too. Counting changes no decision: the tests in
  `test_maze_3d.py`, `test_cupboard_3d.py`, `test_people_3d.py` hold the planner's and the cheat planner's rows on rooms 0 to 2
  to the stored ones and the counts equal on two runs, and the 50-room files `maze_steps_rooms_0.csv`,
  `cupboard_steps_rooms_0.csv`, `people_steps_rooms_0.csv` equal the stored rows 100 of 100 each. Largest plan: maze planner
  38050 steps (cheat planner 57842), hidden room 50643 (47440), people walking 25928 (6263); steps a room: 349949, 138945,
  106015 for the planner; seconds a plan 0.065, 0.058, 0.091 on della-vis1. WIDTH, FILLINGS, FUTURES, DEPTH, LAYER unchanged.

### Decided without CR, to review
- Folder `fastenough/tasks/maze/` holds all three tasks (the hidden room and people walking are the maze's room); file names
  `cupboard*.py` (display name "hidden room") and `people.py`, `people_3d.py` (people walking, not the fire room's people).
- The grid version's `Room` dataclasses are copied into `tasks` (three copies, fields and checks the same); the design files
  are shims. `CLOCKS` and `CHANCES` of the hidden room are also in the tasks copy.
- Origin $(-1.4, 1.0)$: drawing row 0 at $y = 1.0$, so the walked rows 1 to 11 lie on $y = 0.8$ to $-1.2$, inside the floor the
  probe found standable; the cabinets at $y \ge 1.18$ are never entered. Rows are counted from the top, y grows upward.
- The cart and the people are boxes set to a square's centre at the tick the rules say (they jump); contact is judged by
  squares and ticks as the grid version does; bodies may overlap (a person "squeezes past" through the robot's box).
- Marked strips are flat boxes with no collision shape; the fence is the lab's floor edge; only the lab itself is solid.
- The base is set back to the square it left when a step is blocked (contact="blocks"); the gripper close is the pick.
- `reset(seed=None)` builds room 0. In the Session an illegal command costs one tick (the brief's "one tick" rule).
- A cupboard is drawn in the shelf square the bay runs into (opposite the way out), or else the first shelf square beside its
  cell north first (`cupboard.shelf_beside`).
- The hidden room's and people walking's runners also wrote grid-version rows for rooms 50 to 99 (default settings, no setting
  tried) so the checklist's condition 4 has a number; the maze too. `maze_3d` was also run at cart 5 (the stored result's setting).
- No text for a language model was written for any of the three tasks (none exists on the grid version either).
- (Afternoon, `maze3d_more`.) "Made to wait" is the design files' own thinkers in mode "stand" (above), not a new wrapper: for
  the hidden room one wait per plan (per="plan", the file's default), for people walking one wait per command (per="command",
  the file's default, since that planner plans at every command). A search step is a command played in one imagined copy of
  the rules inside `plan`; the columns `wait`, `plans`, `steps_max`, `steps_total` were added to the runners' rows (the stored
  files from the morning keep their old header). Code 12 of the hidden room's and people walking's checklists lost the words
  "none for a planner made to wait".

### Not verified
- Nothing was played on rooms 100 to 149 of the hidden room or people walking. The commands that would, once CR says so:
  `python -m fastenough.design.cupboard_3d --first 100 --rooms 50 --allow-kept-back --out ...` and the same with
  `people_3d`, each also with `--simulator`.
- The 3D room was run with `realistic_bg=False` only; nothing was looked at with a camera.
- The rows for rooms 0 to 99 of the hidden room and people walking were made today and nobody has reviewed them.
## 14. What was built on Dec 18 (Della, later the same day): the falling object in the 3D room

CR decided (Dec 18): an inner wall is a marked strip of floor the robot's centre may not enter, with no solid body;
squares stay $0.2$ m; so rules, rooms and stored scores stay. On that, way E of section 7.2 was built on Della
(della-vis1, worktree `~/fastenough_wt_grid3d`, branch `della-grid-tasks-3d`), in four chunks, each committed:

```
fastenough/tasks/bench/
  rooms.py        the rooms, moved unchanged from design (design/bench_rooms.py still gives every name)
  rules.py        the rules one tick at a time (Bench), read from the room; 7 tests, no simulator
  env3d.py        NEW (207 lines): the 3D room. The board at ORIGIN (-1.3, 0.8) on the lab floor; the fence (the base's
                  centre may stand on floor squares only: one rule for the edge and the marked strips); the bench, one
                  solid box over columns 1 to 12, one square further back than the drawing, 0.3 m high; flasks that
                  rock while they wobble; gripper close = grab or pick, open = put down; gym id fastenough/Bench3D-v0
  skills.py       NEW (216 lines): Skills (drive one square in 4 ticks at 0.05 m a tick, stand under a flask, take, put
                  down) and Session (observe = bench_grid.observe's dictionary; menu; do = the grid version's five
                  commands, carried out as bench_grid.step and advance do); play() to the end
  tests/test_env3d.py (5), tests/test_skills3d.py (5)
fastenough/design/
  bench_3d.py     NEW (190 lines): one row per room in either world (--simulator), the command list's digest in every row,
                  --check (both worlds, room by room), --compare, --lead (paired 95 % interval)
  test_bench_3d.py NEW (4 tests): rules.py equals bench_grid.step command by command; rooms 0 to 2 equal in the simulator
                  for 7 agents (about 90 s; -k "not simulator" skips it); compare and lead
  results/bench_3d/  27 files of rows: <agent>_{grid,3d}_rooms_0.csv (rooms 0 to 49, both worlds), <agent>_grid_rooms_50.csv
                  (rooms 50 to 99), <agent>_waiting_grid_rooms_0.csv (made to wait 2, 5, 10, 20, 30, 50 ticks),
                  random20_grid_rooms_{0,50}.csv (20 plays a room)
```

**The standard, met.** Random play (one play a room), the old reflex, the fair simple rule, the short rule, the planner
in both settings (search A, search B) and the cheat planner (foresight): on rooms 0 to 2 and then on rooms 0 to 49,
every row of the 3D room equals the grid version's in score, last tick, number of commands and the digest of the whole
command list (350 of 350 rows, `python -m fastenough.design.bench_3d --compare`). One fix was needed on the way: the
drive now counts an arrival on the run's last tick as a whole walk, as the grid version does (room 1, search B, before
the fix: 0.9167 against 0.9583). A 3D run of 50 rooms took 3 to 5 minutes an agent on Della (0.0035 s a step).

**Numbers (grid version = 3D room), mean score over rooms 0 to 49 / 50 to 99** (`fastenough/design/results/bench_3d/`):
random (20 plays) 0.002 / 0.003; old reflex 0.305 / 0.309; fair simple rule 0.544 / 0.539; short rule 0.621 / 0.647;
search A 0.658 / 0.674; search B 0.698 / 0.728; cheat planner 0.852 / 0.880. Leads with the paired 95 % interval:
search B minus fair simple +0.153 [+0.122, +0.188] on rooms 0 to 49 and +0.189 [+0.151, +0.227] on 50 to 99; search A
minus fair simple +0.114 [+0.075, +0.151] and +0.135 [+0.101, +0.169]; search B minus short rule +0.076 [+0.054, +0.098]
and +0.081 [+0.045, +0.118]; search A minus short rule +0.037 [-0.004, +0.076] and +0.027 [-0.009, +0.062]. Made to
wait before every command (grid version, rooms 0 to 49): search A 2 ticks 0.641, 5 ticks 0.516, 10 ticks 0.456, 30 ticks
0.223; search B 0.635, 0.477, 0.401, 0.251; at 5 ticks both are below both reflex rules (0.544, 0.621).

**Search steps (Dec 18, later still; condition 8).** `bench_search.Steps` counts one step for every command played
forward in a model room (every call of `bench_grid.step` or `advance` made while planning; `best_plan` takes the same
counter through an optional `steps` argument), and `bench_3d.py` writes `steps_max` (the largest plan of the room) and
`steps_total` in every row. Rooms 0 to 49, grid version, defaults (`results/bench_3d/<agent>_steps_grid_rooms_0.csv`):
largest plan 844 steps (search A, room 25), 1715 (search B, room 1), 7228 (cheat planner, room 22); steps per room on
average 16142, 10511, 5890; time per question 11.2, 4.6, 4.9 ms (this run; the morning's rows gave 38, 17, 17 ms with
other jobs running). The counter changed nothing: all 150 rows equal the stored rows (`--compare`, 0 differ), and the
new test in `test_bench_3d.py` holds rooms 0 to 2 to the stored rows and the counts equal on two runs.

### Decided without CR, to review (Dec 18, Della)

- The bench is 0.3 m high (a low bench): the folded arm reaches 0.06 m past the base's front from 0.39 m up, so a solid
  bench of counter height with its front 0.3 m from the row-1 centres would be touched by the arm and every move beside
  it refused. The other way (a tall bench not on kinder's collision list) was not taken.
- The board's place on the lab floor: cell (0, 0) at (-1.3, 0.8); the bench's back edge at y = 1.1, 0.08 m from the
  lab's cabinet doors (y >= 1.18). The strip and the marked strips are flat boxes 3 to 5 mm high, visual only.
- The fence judges the base's centre by the square it is in (plan.cell_of), so the centre stops 0.05 m into the square
  next to a marked strip (the first 0.05 m step is allowed, the second refused); the base's edge hangs 0.175 m over it.
- The gym id is `fastenough/Bench3D-v0`, not under `firelab/`.
- Random play in the 3D rows is one play a room (stream "bench random <room> play 0"), so that the two worlds can be
  held equal row by row; the 20-play rows exist for the grid version only.
- Rooms 0 to 49 and 50 to 99 were played, as the Della brief said, although bench_rooms.make_room's text calls rooms
  100 to 149 the measured ones and 0 to 2 smoke only. Rooms 150 to 199 were not played (the runner refuses them).
- The rows carry a 12-hex-digit sha1 digest of the command list, not the list itself.
- Chunks 1 and 2 are 259 and 297 lines with their tests, over the 250 asked for.
- The search step's unit: a command played forward in a model room, not a state expanded (the planner expands no tree;
  the cheat planner's `best_plan` does, but both call the rules once per command, and that is where the time goes).
  To reach `best_plan`, `bench_plan.py` got an optional `steps` argument (default None: nothing changes).
