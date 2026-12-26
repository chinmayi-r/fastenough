# fastenough

Fifteen tasks for a simulated robot in a room that keeps changing while the robot decides what to do. The tasks are for comparing players that take different amounts of time to decide.

- A player is whatever chooses the robot's commands: a rule, a search, a language model, or a program.
- Time is counted in ticks. One tick is 0.1 s.
- The time a player takes to decide can be counted in ticks too: ticks = ceil(seconds x 10) ([clock.py](fastenough/tasks/fire/clock.py)). The room moves on during those ticks.
- A room is named by a number. The same number is the same room every time, for every player.
- The tasks run in the lab room of the kinder simulator ([kindergarden](https://github.com/Princeton-Robot-Planning-and-Learning/kindergarden) at commit `86c55a4`, on the pybullet physics engine). This page calls that room the 3D room.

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

`tasks` imports nothing from `design` or `research`, and `design` imports nothing from `research`. [test_layers.py](fastenough/test_layers.py) checks this.

## What it runs on

Python 3.10 with kindergarden at commit `86c55a4` and these versions: numpy 1.26.4, gymnasium 1.4.0, scipy 1.14.0, shapely 2.1.2, dill 0.4.1, relational_structs 0.0.1, prpl_utils 0.0.7, pybullet_helpers 0.1.2, pybullet-arm64 3.2.8, tomsgeoms2d 0.0.1, pytest 9.2.0, matplotlib, pillow. The install commands with these versions are in [scripts/della_firelab_setup.sh](scripts/della_firelab_setup.sh), written for Princeton's Della cluster.

## Quickstart

Run the commands on this page from the top of the repository, with `PYTHONPATH` set to it (`export PYTHONPATH=$PWD`).

```bash
python -m fastenough.research.fire.run_tasks --task fire --agents random reflex --first 0 --rooms 3 --out my_fire.csv
```

This plays rooms 0, 1 and 2 of the `fire` task in the 3D room, once with random play and once with the reflex rule. It writes one row per room and player to `my_fire.csv`. It takes about 20 seconds on a laptop and calls no model. To check your copy: in rooms 0, 1 and 2 the reflex rule scores 0.625, 0.619 and 0.708, and random play scores 0, 0 and 0.042.

## Running the tasks

### Commands and players

Each row of the table is one command: a Python module, run as `python -m <command>`. In every command, `--first 0 --rooms 3` plays three rooms starting at room 0, and `--out` names the file to write. The table gives the main players of each command. `--help` lists the other players and every setting of the task. Some flags and columns say `agent` where this page says player.

| Command | Tasks | Players |
| --- | --- | --- |
| `fastenough.research.fire.run_tasks` | The eleven fire-room tasks, chosen with `--task` | `--agents random reflex`. On `timed` also `planner` and `cheat_planner` |
| `fastenough.research.fire.rooms_planners` | The fire-room tasks other than `timed`, chosen with `--task` | `--agent planner` or `--agent cheat_planner` |
| `fastenough.tasks.fire.run` | `fire` | `--agents random reflex planner`, and a written program with `--program` |
| `fastenough.design.maze_3d` | maze | `--players random reflex planner cheat_planner` |
| `fastenough.design.bench_3d` | falling object | `--agent`, one of `random`, `short_rule`, `planner_a`, `planner_b`, `cheat_planner` |
| `fastenough.design.people_3d` | people walking | `--players random reflex planner cheat_planner` |
| `fastenough.design.cupboard_3d` | hidden room | `--players random reflex planner cheat_planner` |

Every task has a grid version: the same rules on squares, played without the simulator. `run_tasks` and `tasks.fire.run` play in the 3D room. The other five play the grid version unless `--simulator` is added.

The falling object has three fixed rules and two settings of the planner. `short_rule` is one of the rules, and `planner_a` and `planner_b` are the two settings.

### Examples

No command here calls a model. Each takes about a minute or less for three rooms on a laptop.

A fire-room task with the planner, then with the cheat planner:

```bash
python -m fastenough.research.fire.rooms_planners --task alarm --agent planner --first 0 --rooms 3 --out my_alarm_planner.csv
python -m fastenough.research.fire.rooms_planners --task alarm --agent cheat_planner --first 0 --rooms 3 --out my_alarm_cheat_planner.csv
```

The timed task with the reflex rule, the planner and the cheat planner:

```bash
python -m fastenough.research.fire.run_tasks --task timed --agents reflex planner cheat_planner --first 0 --rooms 3 --out my_timed.csv
```

The fire task with the planner, then with a written program:

```bash
python -m fastenough.tasks.fire.run --agents random reflex planner --first 0 --rooms 3 --out my_fire_run
python -m fastenough.tasks.fire.run --program fastenough/tasks/fire/examples/reflex_program.py --first 0 --rooms 3 --out my_program_run
```

Here `--out` names a folder, and each run writes `rows.csv` and `summary.json` into it. The example program plays the reflex rule, so it scores what the reflex rule scores. [PROGRAM_API.md](fastenough/tasks/fire/PROGRAM_API.md) lists what a written program is given and what it may return.

The four tasks with their own floor:

```bash
python -m fastenough.design.maze_3d --players random reflex planner --first 0 --rooms 3 --out my_maze.csv
python -m fastenough.design.bench_3d --agent short_rule --first 0 --rooms 3 --out my_falling_object.csv
python -m fastenough.design.people_3d --players random reflex planner --first 0 --rooms 3 --out my_people_walking.csv
python -m fastenough.design.cupboard_3d --players random reflex planner --first 0 --rooms 3 --out my_hidden_room.csv
```

A player that is made to wait before every command, while the room moves on:

```bash
python -m fastenough.design.bench_3d --agent planner_a --charge 0 5 --first 0 --rooms 3 --out my_wait.csv
```

The flag for the wait is named `--charge`. `--charge 0 5` plays every room twice: once with no wait, and once with the planner made to wait 5 ticks before every command. `rooms_planners` takes `--charge` in the same way.

### Files a run writes

| File | Contents |
| --- | --- |
| The `--out` file of `run_tasks` | One row per room and player: `task`, `room`, `agent`, `score`, `ticks` played, `health` left out of 100, the number of `commands` given, then columns that belong to single tasks (for example `door_shut`, `glass_steps`, `people_saved`) |
| The `--out` file of `rooms_planners` | One row per room and wait: `agent`, `charge` (ticks waited before every command), `world`, `score`, `ticks`, `health`, `commands` |
| `rows.csv` in the `--out` folder of `tasks.fire.run` | One row per room and player: `score`, `ticks`, `health`, `commands`, and `decide_s`, the seconds the player took to decide, added up over the room |
| `summary.json` in the same folder | For each player: the number of rooms, the mean score, and the difference to the reflex rule on the same rooms with its 95% interval |
| The `--out` file of `maze_3d`, `people_3d`, `cupboard_3d` | One row per room and player: `world`, `score`, `ticks`, `commands`, and `command_list`, every command the player gave |
| The `--out` file of `bench_3d` | One row per room and wait: `agent`, `charge`, `world`, `score`, `ticks`, `commands`, and `log`, a short code that is the same for two rows when the same commands were given at the same ticks |

In the `world` column, `board` is the grid version and `simulator` is the 3D room.

### Stored results and the plot

The rows of the runs already made are in the repository: [fastenough/research/fire/results/](fastenough/research/fire/results/) for the fire-room tasks and [fastenough/design/results/](fastenough/design/results/) for the four tasks with their own floor. One row is one player in one room. The stored 3D rows of the four tasks with their own floor were made on Linux, on Princeton's Della cluster.

```bash
python fastenough/research/fire/scripts/thinking_time_plot.py
```

This reads stored rows and plays nothing. It takes about 20 seconds on a laptop and writes `thinking_time.png` and `thinking_time.csv` into `fastenough/research/fire/results/tasks/plots/`. The picture has one panel for each of six tasks (fire, alarm, glass, combo, burst, lockdown; rooms 0 to 49). Each panel plots the score of the language model Claude Opus against the seconds each of its calls takes. Beside it are two players on the same rooms: a written program (the legend's "compiled program") and the fair oracle.

## Tests

```bash
python -m pytest -q fastenough/tasks/fire fastenough/test_layers.py
```

These are the 257 tests of the fire-room tasks and of the import rule between `tasks`, `design` and `research`. They take about 8 minutes on a laptop.

## Further documentation

- [TASKS.md](fastenough/research/fire/TASKS.md): the experiments on the fire-room tasks, with the settings of each task and how each was chosen.
- [PROGRAM_API.md](fastenough/tasks/fire/PROGRAM_API.md): what a written program is shown and what it may answer.
- [results/tasks/README.md](fastenough/research/fire/results/tasks/README.md): a guide to the folders of stored rows of the first seven tasks.
