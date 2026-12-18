# Timed items: the size of a full plan in search steps (Dec 18, 2026, Della)

Checklist condition 8 asks for the search steps of the largest plan. No stored timed row records steps: the planner
rows in `fastenough/research/fire/results/tasks/timed_rooms_0/planners_000.csv` and `planners_025.csv` and in
`timed_rooms_50/timed_050.csv` keep `think_mean` and `think_max` (seconds a decision took in the 3D room) and
`board_scores.csv` keeps only scores. `fastenough.tasks.fire.timed_planner.plan` counts the states it opens in its
`spent` list (one number per plan), so the count was measured by playing the planner and the cheat planner on the grid
version (`fastenough.design.timed_grid.load`, no search limit, the planner's own settings), one plan per decision.

Command (repo root, Della, `~/iw-thinking-fast/pyk310/bin/python`, `PYTHONPATH=$PWD`):

    python -u paper/_work/dec18/timed_plan_size.py --first 0 --rooms 100 --out timed_plan_size_rooms_0_99.csv

Rows: `fastenough/research/fire/results/tasks/timed_rooms_0/planner_steps_rooms_0_99_dec18.csv` (room, agent, items,
timed_items, score, ticks, commands, plans, steps_max, steps_sum, seconds). Every room has 8 items, 5 of them timed
(3 bake, 2 ferment), so there is no split by item count.

| agent | rooms | largest plan (steps) | in room | mean of each room's largest | median | mean steps per plan | plans a room | rooms with a plan over 20,000 |
|---|---|---|---|---|---|---|---|---|
| planner (what is shown) | 0-49 | 44,086 | 20 | 12,115 | 9,433 | 1,507 | 11.1 | 10 |
| planner (what is shown) | 50-99 | 50,708 | 80 | 14,603 | 11,442 | 1,908 | 10.9 | 12 |
| planner (what is shown) | 0-99 | 50,708 | 80 | 13,359 | 11,289 | 1,706 | 11.0 | 22 |
| cheat planner | 0-49 | 58,496 | 31 | 9,833 | 7,288 | 1,221 | 11.4 | 6 |
| cheat planner | 50-99 | 55,453 | 67 | 12,482 | 9,211 | 1,518 | 11.0 | 8 |
| cheat planner | 0-99 | 58,496 | 31 | 11,157 | 8,674 | 1,366 | 11.2 | 14 |

A plan takes 1.67 s a room on average on della-vis1 for the planner (12.39 s the slowest room) and 0.43 s for the
cheat planner. The first plan of a room is the largest in most rooms: later plans have fewer items left.

The same run replayed the grid version: its score, ticks and command count equal the 3D room's stored rows in
100 of 100 rooms for the planner (`planners_0*.csv` rooms 0 to 49, `timed_050.csv` rooms 50 to 99) and in 50 of 50
for the cheat planner (rooms 0 to 49; no 3D rows exist for it on rooms 50 to 99); its scores equal `board_scores.csv`
in 200 of 200 rows.
