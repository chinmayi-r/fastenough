# fastenough

**What this is.** Tasks for a robot where the world keeps moving while the robot thinks, so every second of
thinking has a price. In every task a fire spreads in the lab room, and the robot carries items to a safe strip
before the room burns. Six tasks add one thing each to the fire: an alarm with a hidden deadline, glass on the floor,
wind, a flood, people to rescue, and an extinguisher ([TASKS.md](fastenough/research/fire/TASKS.md)). It runs on the lab's kinder simulator (kindergarden at commit `86c55a4`, pybullet).

**What it is for.** To study when thinking is worth its time. A simple rule that never thinks and a strong model
that thinks slowly should both fall short, so that there is something to gain from choosing between them.

**Where things are.**

| folder | what is in it |
|---|---|
| [fastenough/tasks/fire/](fastenough/tasks/fire/) | the fire task: the rules, the room, the commands, the score, the baselines, and its tests |
| [fastenough/design/](fastenough/design/) | the tools used to choose the task's settings |
| [fastenough/research/fire/](fastenough/research/fire/) | experiments on the fire task, their scripts and every run |
| [llm_notes/](llm_notes/) | working notes of the coding sessions: plan, design, log of runs, numbered assumptions |
| [scripts/](scripts/) | setting up the simulator |

`tasks` imports nothing from `design` or `research`, and `design` imports nothing from `research`.
[fastenough/test_layers.py](fastenough/test_layers.py) checks this.

## The result so far, in short

On rooms 0-99 of all seven tasks ([TASKS.md](fastenough/research/fire/TASKS.md) sections 7 and 10):

- **A one-line rule improves when it picks up nearby items on the way home** ("batching"), by 0.03-0.07 on every task.
- **Liane's method works**: a strong model writes, before the game, a Python program from recorded games, and the
  program plays in milliseconds. Taught by a slow planner's games instead of a slow language model's, the program is
  better on 6 of 7 tasks and comes within 0.01-0.05 of the planner on four of them.
- **What is left to the oracle has two parts.** One is information no robot has (on the alarm, knowing the deadline
  is worth 0.14). The other is search a better program could still capture (on the fire, the fair planner is level
  with the oracle, 0.14 above the program).

| task | reflex | best rule with batching | program taught by Haiku | program taught by the planner | fair planner | oracle |
|---|---|---|---|---|---|---|
| fire | 0.61 | 0.68 | 0.68 | 0.70 | 0.84 | 0.85 |
| alarm | 0.55 | 0.64 | 0.58 | 0.62 | 0.69 | 0.83 |
| glass | 0.46 | 0.63 | 0.63 | 0.73 | 0.74 | 0.83 |
| wind | 0.52 | 0.55 | 0.61 | 0.66 | 0.68 | 0.74 |
| flood | 0.52 | 0.56 | 0.59 | 0.69 | 0.73 | 0.77 |
| people | 0.37 | 0.48 | 0.59 | 0.53 | 0.56 | 0.65 |
| extinguisher | 0.61 | 0.68 | 0.70 | 0.74 | 0.86 | 0.91 |

Since the Dec 1 meeting (sections 12-13): Opus playing live is the best agent only when a call costs under about a
second; on the real clock it takes 3-4.5 s a call and loses to the program on every task by 0.27-0.42
([the plot](fastenough/research/fire/results/tasks/plots/thinking_time.png)). On three composed tasks (combo, a hidden
pipe burst, a hidden lockdown) the program is level with the planner it learned from. Learning a better program beats
learning when to think: a language model as a live router is the worst agent, a compiled router gains at most 0.03.
A program that keeps learning from the planner's criticism improves on burst and combo without forgetting.

## The fire room

- A grid of 16 columns by 15 rows; one cell is 0.2 m; one tick is 0.1 s.
- One partition across row 5 with one doorway. Rows 11 and above are the safe strip.
- 8 items with values 1, 2, 3, 5 or 8. An item on a burning cell loses 2 % of its value per tick until it is picked.
- The robot has health 100 and loses 2 per tick while its cell burns.
- An episode ends when half the floor burns, after 500 ticks, or at health 0.
- Score = value banked on the safe strip / value on the floor at the start.
- A room is named by a number (its seed). The same number is the same room every time.

The room exists twice, room for room:

| name | file | what it is |
|---|---|---|
| the rule check | [gate.py](fastenough/tasks/fire/gate.py) | a small board model of the rules, fast, used to choose the rule set |
| the simulator | [env.py](fastenough/tasks/fire/env.py) | the actual task on kinder and pybullet |

## How to run it

Set up the simulator once with [scripts/della_firelab_setup.sh](scripts/della_firelab_setup.sh). Then, from the top
of the repository with `PYTHONPATH` set to it:

```
python -m pytest -q fastenough
python -m fastenough.tasks.fire.run --agents random reflex planner --first 0 --rooms 5 --out my_run
python -m fastenough.tasks.fire.run --program fastenough/tasks/fire/examples/reflex_program.py --first 50 --rooms 5 --out my_program_run
python -m fastenough.research.fire.run_rooms --tag my_run --agents random reflex --first 0 --rooms 5
```

- In place of `PYTHONPATH`, `pip install -e .` at the top of the repository also works. Then a room can be made
  from any folder by its id, `fastenough.tasks.fire:firelab/FireLab3D-l2-v0`.
- The second line plays the three baselines and writes `rows.csv` and `summary.json` into the folder you name.
  **This runner is provisional:** it was built from the fire task alone, and its settings and files may change.
- The third line plays a program beside the reflex in the same rooms.
- The fourth line is the research runner, the one every stored result comes from. A run named `my_run` writes into
  `fastenough/research/fire/results/firelab_sim/my_run/`. `--help` lists every setting.

Runs that call a model go through a gateway whose address is not kept in this public repository: export
`KT_API_BASE` first. The key is read from a file and never printed.

## How to add an agent

Write a program: one Python file with a class `Policy` that has `decide(obs)`. What it sees and what it may answer
is in [PROGRAM_API.md](fastenough/tasks/fire/PROGRAM_API.md). A worked example is
[examples/reflex_program.py](fastenough/tasks/fire/examples/reflex_program.py). Play it with the third line above.

## The agents that exist

| name | where | what it does |
|---|---|---|
| `random`, `reflex` | [tasks/fire/agents.py](fastenough/tasks/fire/agents.py) | random commands; a simple rule that gets an item, brings it home and never enters fire |
| `always`, `commit`, `moving` | [tasks/fire/thinkers.py](fastenough/tasks/fire/thinkers.py) | a planner before every command; a planner that plans once; the reflex acting while the planner plans |
| `model`, `rrara1` | [research/fire/model_agents.py](fastenough/research/fire/model_agents.py) | a language model asked before every command; the rule acting while a model checks it in the background |
| a program | [tasks/fire/programs.py](fastenough/tasks/fire/programs.py) | a Python file with no model call |
| the fast rules, `<rule>+batch` | [research/fire/run_tasks.py](fastenough/research/fire/run_tasks.py) | each task's one-line variant of the reflex; `+batch` first picks up items within 3 cells before going home |
| `oracle` | [research/fire/oracle.py](fastenough/research/fire/oracle.py) | at every decision tries each command and lets a rule finish the room; it replays the true future, so it cheats and is an upper bound |
| `fair_oracle_K` | [research/fire/oracle.py](fastenough/research/fire/oracle.py) | the same search over K imagined futures that redraw everything not yet known; it knows nothing a program could not, but takes up to hours per room |
| Liane's method | [research/fire/compile.py](fastenough/research/fire/compile.py) | Opus writes a program from recorded games: of a slow model (`--teacher model`) or of the fair oracle (`--teacher planner`); the program is then tested on rooms it never saw |

Thinking time is charged in ticks, ticks = ceil(seconds x 10) ([clock.py](fastenough/tasks/fire/clock.py)).

## Where the results are

| folder | what is in it |
|---|---|
| [results/firelab_sim/](fastenough/research/fire/results/firelab_sim/) | the simulator runs. One folder per run, one row per room and agent in `rows_*.csv`. The saved games are not in git. |
| [results/firelab_gate/](fastenough/research/fire/results/firelab_gate/) | the rule check's files |
| [results/firelab_compiled/](fastenough/research/fire/results/firelab_compiled/) | programs written before the game by a model, and their test files |
| [results/tasks/](fastenough/research/fire/results/tasks/) | all seven tasks: every agent's rows, the oracles, the programs (its [README](fastenough/research/fire/results/tasks/README.md) says which folder is which) |

Scripts in [fastenough/research/fire/scripts/](fastenough/research/fire/scripts/) read these files and play nothing:
`all_agents_table.py` (every agent on rooms 0 to 49), `gap_table.py` (every run against the reflex),
`liane_summary.py` (a program on rooms 50 to 99 beside the other agents), `run_summary.py` and
`model_run_summary.py` (one run in detail).

The earlier work on the HAZARD benchmark is in a separate repository, `thinking-fast-hazard`.
