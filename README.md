# fastenough

Fifteen tasks for a simulated robot in a room that keeps changing while the robot decides what to do. The tasks are for comparing players that take different amounts of time to decide.

- A player is whatever chooses the robot's commands: a rule, a search, a language model, or a program.
- Time is counted in ticks. One tick is 0.1 s.
- The time a player takes to decide can be counted in ticks too: ticks = ceil(seconds x 10) ([clock.py](fastenough/tasks/fire/clock.py)). The room moves on during those ticks.
- A room is named by a number. The same number is the same room every time, for every player.
- The tasks run in the lab room of the kinder simulator ([kindergarden](https://github.com/Princeton-Robot-Planning-and-Learning/kindergarden) at commit `86c55a4`, pybullet).

## The tasks

In every task the robot collects items, carries them in its bag, and brings them to a part of the floor called the safe strip. Only what reaches the safe strip counts.

Eleven tasks share the fire room: a floor of 16 by 15 cells with one partition and one doorway. Score = value brought to the safe strip / value of all items (in `timed`, each item counted at its best value).

- `fire`: a fire starts in one cell and spreads. An item on a burning cell loses value, and the robot loses health while it stands in fire.
- `alarm`: the fire, and a deadline the robot is not told at the start. An alarm goes off 30 ticks before the deadline. At the deadline the doorway closes.
- `glass`: the fire, and pieces of glass in the doorway and on other cells. Stepping on a piece costs health. Sweeping a cell clear costs ticks.
- `wind`: the fire spreads faster downwind. The wind turns at a tick the robot is not told.
- `flood`: water spreads from a leak. The robot is slower in water, items in water lose value, and wet floor does not burn.
- `people`: a person lies beyond the partition and must be brought out. A person is worth more than an item and the robot walks slower with one.
- `extinguisher`: one extinguisher with 3 sprays lies on the floor. A spray puts out the fire around one cell.
- `combo`: alarm, glass and people in one room.
- `burst`: the fire task until a pipe bursts at a hidden tick between 100 and 300. From then on water spreads as in `flood`.
- `lockdown`: the fire task, but in each room, with chance one half, an alarm sounds at a hidden tick and the doorway shuts 60 ticks later.
- `timed`: items go through phases (a bake item: rise, hold, burn). The robot is shown a range for the ticks left in a phase, never the end time.

Four tasks have their own floor. Score = value brought to the safe strip / value of all items in the room.

- maze: the robot fetches items from aisles one square wide while a slow cart follows it. If the cart reaches the robot, the run ends and the bag is lost.
- falling object: flasks on a bench start to wobble at hidden ticks. A flask can be caught only while it wobbles. After the wobble it is gone.
- people walking: the maze's floor with six people walking fixed routes. Each contact with a person takes 2 points off the value brought home.
- hidden room: eight closed cupboards in the maze, with the cart. A cupboard shows what it holds only after the robot has opened it.

The rules of each task are written in its file. `combo`, `burst` and `lockdown` are put together in `env.py`.

## The players

Each player has one name, the same in every command ([names.py](fastenough/names.py)).

- **Random play** (`random`): picks among the allowed commands at random.
- **The reflex rule** (`reflex`): a fixed rule with no search. On the fire-room tasks: the most valuable item first, to the safe strip after every pick, never into fire.
- **The planner** (`planner`): a search over the orders in which the commands can be given. It is told nothing about the future of the room. The falling object has two settings of it, `planner_a` and `planner_b`.
- **The cheat planner** (`cheat_planner`): the same search, told the future of the room. Its score shows what a room allows.
- **A written program** (`--program file.py` on the fire task): a Python file that plays with no model call.
- **The cheat oracle and the fair oracle** ([oracle.py](fastenough/research/fire/oracle.py), fire-room tasks): players that need no planner written for the task. At every decision they try each command on the menu by playing the room forward in the simulator and letting a fast rule finish (the reflex rule, or the task's own fast rule), and they take the command with the best final score. The cheat oracle plays forward the room's real future. The fair oracle redraws everything not yet known, K times, and takes the best mean score. In stored rows they are `oracle` and `fair_oracle_K`.

## Where things are

- [fastenough/tasks/fire/](fastenough/tasks/fire/): the eleven fire-room tasks. One file per added rule (`alarm.py`, `glass.py`, `wind.py`, `flood.py`, `people.py`, `extinguisher.py`, `timed.py`) and the room in `env.py`. Random play and the reflex rule are in `agents.py`. The planner's search is in `planner.py`, and `thinkers.py` holds the loop that asks the planner before every command. `programs.py` plays a written program.
- [fastenough/tasks/maze/](fastenough/tasks/maze/): maze, people walking (`people.py`) and hidden room (`cupboard.py`) in the simulator.
- [fastenough/tasks/bench/](fastenough/tasks/bench/): falling object in the simulator.
- [fastenough/design/](fastenough/design/): grid versions of the tasks (the same rules, played without the simulator), the players and commands of the four tasks with their own floor, and the tools used to choose task settings. [fastenough/design/results/](fastenough/design/results/) holds their stored rows.
- [fastenough/research/fire/](fastenough/research/fire/): experiments on the fire-room tasks, written up in [TASKS.md](fastenough/research/fire/TASKS.md). [results/](fastenough/research/fire/results/) holds the stored rows: one row is one player in one room. [results/tasks/README.md](fastenough/research/fire/results/tasks/README.md) is a guide to the folders of the first seven tasks.
- [llm_notes/](llm_notes/): working notes of the coding sessions.

`tasks` imports nothing from `design` or `research`, and `design` imports nothing from `research`. [test_layers.py](fastenough/test_layers.py) checks this.

## What it runs on

Python 3.10 with kindergarden at commit `86c55a4` and these versions: numpy 1.26.4, gymnasium 1.4.0, scipy 1.14.0, shapely 2.1.2, dill 0.4.1, relational_structs 0.0.1, prpl_utils 0.0.7, pybullet_helpers 0.1.2, pybullet-arm64 3.2.8, tomsgeoms2d 0.0.1, pytest 9.2.0, matplotlib, pillow. The install commands with these versions are in [scripts/della_firelab_setup.sh](scripts/della_firelab_setup.sh), written for Princeton's Della cluster.

## Play rooms

From the top of the repository, with `PYTHONPATH` set to it (`export PYTHONPATH=$PWD`). No command here calls a model.

A fire-room task, with random play and the reflex rule (a simple rule that fetches an item, brings it home and never enters fire):

```
python -m fastenough.research.fire.run_tasks --task fire --agents random reflex --first 0 --rooms 3 --out my_fire.csv
```

- `--task` takes any of the eleven names above.
- The file has one row per room and player, with the score and the ticks played.
- Three rooms take about half a minute on a laptop.
- To check your copy: on `fire`, the reflex rule scores 0.625, 0.619 and 0.708 in rooms 0, 1 and 2.

The fire task with the planner (a search that is told nothing about the future), and an example written program (a Python file that plays with no model call; this one plays the reflex rule):

```
python -m fastenough.tasks.fire.run --agents random reflex planner --first 0 --rooms 3 --out my_fire_run
python -m fastenough.tasks.fire.run --program fastenough/tasks/fire/examples/reflex_program.py --first 0 --rooms 3 --out my_program_run
```

Each writes `rows.csv` and `summary.json` into a new folder. What a written program sees and what it may answer is in [PROGRAM_API.md](fastenough/tasks/fire/PROGRAM_API.md).

The four other tasks, on their grid versions. Each takes under half a minute for three rooms:

```
python -m fastenough.design.maze_3d --players random reflex planner --first 0 --rooms 3 --out my_maze.csv
python -m fastenough.design.bench_3d --agent short_rule --first 0 --rooms 3 --out my_falling_object.csv
python -m fastenough.design.people_3d --players random reflex planner --first 0 --rooms 3 --out my_people_walking.csv
python -m fastenough.design.cupboard_3d --players random reflex planner --first 0 --rooms 3 --out my_hidden_room.csv
```

- `short_rule` is one of the falling object's rules.
- With `--simulator` the same players play the 3D room. The stored 3D rows of these four tasks, in [fastenough/design/results/](fastenough/design/results/), were made on Linux, on the Della cluster.
- Every command lists its players and settings with `--help`.

## Redraw a plot from the stored rows

```
python fastenough/research/fire/scripts/thinking_time_plot.py
```

This reads stored rows, plays nothing, and takes about 20 seconds on a laptop. It writes `thinking_time.png` and `thinking_time.csv` into `fastenough/research/fire/results/tasks/plots/`. The picture has one panel for each of six tasks (fire, alarm, glass, combo, burst, lockdown; rooms 0 to 49). Each panel shows the score of the language model Claude Opus against the number of seconds each of its calls takes, beside two players on the same rooms: a written program (the legend's "compiled program") and the legend's "fair oracle", a search that is told nothing about the future.

## Tests

```
python -m pytest -q fastenough/tasks/fire fastenough/test_layers.py
```

These are the 257 tests of the fire-room tasks and of the layers. They take about 8 minutes on a laptop.
