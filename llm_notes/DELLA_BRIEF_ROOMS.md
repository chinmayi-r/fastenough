# Brief for Della: the planner on Liane's tasks, grid version

Written Dec 1, 09:50, by the laptop session. CR's words to that session at 09:39: "pushed, use della for the rest. dont keep asking me to push cant you do it youself this is so finiky?" and at about 09:50: "della om".

No simulator, no model, no key, no cost. CPU only. The meeting is at 11:00 Eastern, so part A matters most.

## 0. Before anything

- Merge `origin/spoil-delicate` into the clone. The clone has 2 result commits of its own, so it is a merge, not a fast-forward.
- Read `llm_notes/DESIGN.md` chunks 18 and 19, and `llm_notes/ASSUMPTIONS.md` A123 to A125.
- Run `python -m pytest fastenough/design/test_rooms_grid.py -q`. 10 tests, none starts the simulator. Stop and report if one fails.

All commands are run from the repository root with `PYTHONPATH=.`.

## A. Rooms 0 to 49

Into `fastenough/research/fire/results/tasks/board_planners_v2/`. The files for alarm, wind, flood (careful, known, charged) and people (careful, known) are already there from the laptop. Do not play those again.

```
P="python -m fastenough.research.fire.rooms_planners --first 0 --rooms 50 --limit 20000"
V=fastenough/research/fire/results/tasks/board_planners_v2
$P --task glass  --agent planner_shown --caution 1.5 --out $V/glass_careful.csv
$P --task glass  --agent planner_known               --out $V/glass_known.csv
$P --task glass  --agent planner_shown --caution 1.5 --charge 10 20 50 --out $V/glass_charged.csv
$P --task people --agent planner_shown --caution 1.5 --charge 10 20 50 --out $V/people_charged.csv
for T in alarm wind flood people glass; do $P --task $T --agent planner_shown --caution 1.0 --out $V/${T}_average.csv; done
```

One process each, side by side. On the laptop on mains a run of 50 rooms took 1 to 2 minutes for alarm, wind and flood, about 4 for people, about 10 for glass. A charged run plays 3 episodes a room.

## B. Rooms 50 to 99

B1, the grid version against Liane's stored simulator rows in `results/tasks/all_tasks_rooms_50/`:

```
for T in fire alarm glass wind flood people extinguisher; do
  python -m fastenough.design.rooms_grid --task $T --agents random reflex <the fast rules stored for T> --first 50 --rooms 50 --out fastenough/research/fire/results/tasks/board_rooms_50/$T.csv
done
```

Then count, per task, the episodes where score, ticks, health and commands all equal the stored row. On rooms 0 to 49 it was every episode: 1,200 of 1,200.

B2, the planners, into `fastenough/research/fire/results/tasks/board_planners_v2_rooms_50/`, for T in alarm glass wind flood people. For the alarm add `--alarm early` to the two `planner_shown` lines.

```
Q="python -m fastenough.research.fire.rooms_planners --first 50 --rooms 50 --limit 20000"
W=fastenough/research/fire/results/tasks/board_planners_v2_rooms_50
$Q --task $T --agent planner_shown --caution 1.5 --out $W/${T}_careful.csv
$Q --task $T --agent planner_known               --out $W/${T}_known.csv
$Q --task $T --agent planner_shown --caution 1.5 --charge 10 20 50 --out $W/${T}_charged.csv
```

## What to send back

1. The test result.
2. For A: the output of `python -m fastenough.design.rooms_report`.
3. For B1: equal episodes per task.
4. For B2, per file: number of rooms, mean score, and mean of score minus the reflex of `board_rooms_50`.
5. The commit of the result files, and whether it is pushed.

Send A as soon as it is done, and B after.

## Two things to know when reading the numbers

- The alarm's door holds a robot it shut on (A124). The grid version copies that on purpose, so that it equals the simulator.
- Walking in water or with a person takes 15 ticks a cell, not 8 (A125). The planner uses the counted ticks.
