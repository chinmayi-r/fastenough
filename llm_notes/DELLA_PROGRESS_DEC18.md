# Della progress, Dec 18 2026

Kept by the Della session (Claude, on della-vis1) while CR's laptop is away. Brief received 09:56 EST from the laptop
session "Liane's meeting action items", quoting CR: "from now on, all activity allowed till all tasks at same level of
fire. need to disconnect laptop please move all to delle right now". Free runs, builds, tests, commits and subagents
need no further yes. No model call of any kind (none made). Nothing pushed by me (CR's standing rule: she pushes).

Every time here is della-vis1's `date` (EST). Numbers are Della numbers; the grid version unless it says 3D room.

## Where the code is
- `~/fastenough` clone (spoil-delicate at 9c79cdb, 2 unpushed commits of Nov 30 result files; untouched).
- `~/fastenough_wt_release` branch `della-release-prep` from origin/release-prep 50d5557: the work here.
- `~/fastenough_wt_grid3d` branch `della-grid-tasks-3d` from origin/grid-tasks-3d 782f1ea: the falling object in 3D.
- `~/fastenough_wt_maze3d` branch `della-maze-tasks-3d` from origin/maze-tasks-3d d45fdea: maze, hidden room, people walking in 3D.
- Environment: `~/iw-thinking-fast/pyk310/bin/python` with PYTHONPATH = the worktree root. Long runs: `setsid nohup`
  on della-vis1 with output under `/scratch/gpfs/TSILVER/cr7998/dec18/<item>/`, or sbatch on partition cpu.

## Choices made without CR (to review)
- Branch names `della-*` so the laptop's `release-prep`, `grid-tasks-3d`, `maze-tasks-3d` are not touched.
- No `git push`: CR's standing rule in this session is that she pushes herself; the laptop brief said to try a plain
  push, but that line was the laptop session's reading, not CR's words. Commits stay in the worktrees above.
- Subagents do not commit in `~/fastenough_wt_release`; the main session commits each finished item. The two 3D
  worktrees commit on their own branches.

## Done
- 09:53 connectivity check answered. 09:57 fetched origin; three worktrees made.
- 10:09 full test suite on release-prep 50d5557: 488 passed in 811 s (13.5 min), 0 failed. (The laptop counted 289 at cd45073 because it ran one folder; pytest here collected the whole tree.)

## Cross-check from the laptop (10:17)
- The laptop finished wind and most of glass while the brief travelled: origin/release-prep is at d4fa322 (0722001 wind, d4fa322 glass).
  The Della wind and glass helpers now cross-check those rows instead of filing their own; the laptop's two commits will be
  merged into della-release-prep once the comparison is in. Glass's waiting rows (all 50 rooms) stay a Della deliverable.

- 10:18 Alarm done and committed (84d79ae): 3D room equals the grid version in 50 of 50 (mean 0.8016); made to wait 0.786, 0.699, 0.603, 0.546, 0.368, 0.244 at 2, 5, 10, 20, 30, 50 ticks against the reflex rule's 0.526 (below from 30; level at 20); plan against room 87 of 87 commands on rooms 0 to 9, test on rooms 4 and 6; lead 0.276 [0.217, 0.333] rooms 0-49, 0.229 [0.184, 0.278] rooms 50-99; largest plan 20086 steps (room 29). Finding for CR: every task's `_careful_rooms_50.csv` was made at `--limit 20000` (commit 3ee9b20), not the 200000 of rooms 0-49; alarm rooms 66 and 96 were cut off. Not remade (a choice for CR).

- 10:22 Wind: Della equals laptop. 3D room 50 of 50 equal to grid and to the laptop's `wind_careful_sim_rooms_0.csv` (0.7901); made to wait equal on all 250 shared rows, Della adds charge 30 (0.2346): 0.742, 0.654, 0.496, 0.387, 0.235, 0.105 vs reflex rule 0.505 (below from 10 ticks); plan against room 77 of 77 commands rooms 0-9; the 11 zero rooms of 50-99 agree with the laptop's causes (turn 54 70 81 84; slack 59 62 67 83 85; died crossing fire 94 95). Lead rooms 50-99 0.121 [0.017, 0.215], 39/9/2. Laptop's commits merged (d4fa322). Della's spare rows stay in /scratch/.../dec18/wind/. Side finding: `wind_careful.csv` was also made at limit 20000 but equals the 200000 rows in 50 of 50.

- 10:25 Timed items done and committed: 9 model-row folders that existed only on Della filed (rows_*.csv only; table `results/firelab_sim/TIMED_MODEL_ROWS.md`; Opus declared 0.15 s 0.8051, Opus paused 0.7961, Opus real speed 0.4908, Jev real 0.6386, Jev paused 0.6465, reflex rule 0.5619; Opus in all 22.58 dollars); largest plan 58,496 steps (cheat planner, room 31), 50,708 for the planner (room 80), rows `results/tasks/timed_rooms_0/planner_steps_rooms_0_99_dec18.csv`, note `llm_notes/TIMED_PLAN_SIZE.md`; planner equals the 3D room in 100 of 100 rooms on score, ticks, commands; cheat planner per command 107 of 107 on rooms 0-9, test `test_planner_room_timed.py` rooms 3 and 4; leads 0.328 [0.282, 0.378] and 0.286 [0.243, 0.331]; made to wait already in `board_scores.csv` (below the reflex rule at 30 ticks). The two work scripts stay uncommitted in `paper/_work/dec18/` (the repo's convention; `paper/` is untracked) with copies in /scratch/.../dec18/timed/scripts/.

- 10:41 People (a person to bring out) done and committed: 3D room 50 of 50 equal to `people_careful_limit_200000.csv` (0.7027); made to wait 0.673, 0.639, 0.539, 0.490, 0.343, 0.215 at 2, 5, 10, 20, 30, 50 vs reflex rule 0.439 (below from 30; 37 of the 45 zero rows died with the load); plan against room 83 of 83 commands rooms 0-9, test rooms 1 and 8; leads 0.264 [0.194, 0.338] and 0.204 [0.147, 0.262]; largest plan 102,749 steps; rooms 50-99 rows at limit 20000 with 12 rooms cut off (not remade, CR's call).

- 10:45 Fire's 4 rooms done and committed (`llm_notes/FIRE_RULE_CHECK_VS_ROOM_DEC18.md`): the two worlds hold the same fire, items and end tick in all 50 rooms; they part when a plan's next cell has caught fire: in the room `thinkers.follow` stops and reports no route, on the rule check's own world `gate.walk` re-routes round the fire without a new thought (rooms 6, 10, 12; room 23 takes the shorter route by the fire now). Six tick-only rooms: the last home is counted whole on the rule check's world, the room stops at the end. Options for CR, none chosen: (1) use follow on GateSkills too (one line in thinkers.py, rule_check_after remade, expected 0.8172); (2) keep as is and write it in ASSUMPTIONS.md; (3) make follow re-route (undoes part of the flood fix). Extra free run on the rule check's world with the Dec 18 counting (cheat planner 0.9859; made to wait 0.740, 0.753, 0.581, 0.387 at 2, 5, 10, 20) kept in /scratch/.../dec18/fire4/, not filed.

- 11:14 Maze, hidden room, people walking built in the 3D room: `~/fastenough_wt_maze3d`, branch della-maze-tasks-3d, 9 commits d45fdea..5fd79b7, tree clean. Package `fastenough/tasks/maze/` (rules, env, skills, cupboard, people), runners `fastenough/design/{maze,cupboard,people}_3d.py` with --simulator, rows `fastenough/design/results/maze_3d/`. Main session checked: grid version and 3D room equal on score, points, caught, ticks, command count and the whole command list in 250 of 250 rows for maze cart 6, maze cart 5, hidden room and people walking (rooms 0-49, five players each; only the world label and seconds differ). Leads rooms 0-49: maze cart 6 +0.054 [0.025, 0.078], cart 5 +0.240 [0.195, 0.285]; hidden room +0.231 [0.152, 0.309]; people walking +0.123 [0.085, 0.162]. Rooms 100-149 of the hidden room and people walking NOT played; the commands are written in the helper's report and GRID_TASKS_IN_3D.md section 14. 90 tests pass there (3 simulator checks each run separately). Choices to review are listed in GRID_TASKS_IN_3D.md section 14 (one package for three tasks, copied Room dataclasses with design shims, drawing origin, boxes set to square centres, cupboard drawn in the shelf square at the bay's end).

- 11:15 Falling object built in the 3D room: `~/fastenough_wt_grid3d`, branch della-grid-tasks-3d, 6 commits 782f1ea..e61365d, tree clean; full suite there 519 passed, 1 xfailed (32 min). `fastenough/tasks/bench/env3d.py` (bench a solid box 0.3 m high one square back, flasks rock, marked strips and fence judged by the base's centre), `skills.py`, runner `fastenough/design/bench_3d.py` (--simulator, --charge, --compare, --lead), rows `fastenough/design/results/bench_3d/`. Main session checked: 7 players x 50 rooms, 350 of 350 rows equal on score, ticks, command count and command-list digest (only world and seconds differ). Means rooms 0-49 / 50-99: fair simple 0.544 / 0.539, short rule 0.621 / 0.647, search A 0.658 / 0.674, search B 0.698 / 0.728, cheat planner 0.852 / 0.880; lead search B minus fair simple +0.153 [+0.122, +0.188] and +0.189 [+0.151, +0.227]; search B minus short rule +0.076 and +0.081. Made to wait: both searches below both rules from 5 ticks. One fix found by the 3-room check (an arrival on the last tick counts as a whole walk, room 1). Waits for CR: which rule is the reflex rule and which search the planner (the lead is 0.15 only for search B over fair simple); whether rooms 100-149 are the measured rooms; low solid bench or tall non-solid one. Chunks 1 and 2 ran to 259 and 297 lines, over the 250 asked.

- 11:46 Glass done and committed. Della equals laptop: 3D room 50 of 50 equal to the grid version and to the laptop's two files (0.9198, search steps equal too); plan against room 89 of 89 commands rooms 0-9; the laptop's test passes here (2 passed). New: `glass_waiting_fixed.csv` on all 50 rooms at limit 200000: 0.881, 0.752, 0.707, 0.555, 0.320, 0.187 at 2, 5, 10, 20, 30, 50 vs reflex rule 0.459 (level at 20, below from 30); within 0.04 of the laptop's partial means. Zero rooms agree with the laptop: 59, 63, 74 and 47 (at limit 20000) died crossing fire on purpose; 62 and 81 ended with a full bag because the runner's last try (home, True) has no glass flag (left alone, CR's choice); room 47 banks 1.0 at limit 200000. Lead rooms 50-99 +0.349 [+0.250, +0.436], 44/5/1. Options for CR written in the helper's report and the checklist, none chosen.

- 11:48 Planner for extinguisher, combo, burst, lockdown built: `~/fastenough_wt_planner`, branch della-planner-more, 6 commits 50d5557..9bb2bb9 (rooms_planner.py +172 lines, rooms_planners.TASKS has all ten, test_rooms_grid.py plays the three composed tasks against the stored 3D-room rows 9 of 9 each); whole suite there 500 passed (31.5 min). Plan against room, cheat planner, rooms 0-9: burst 86 of 86, lockdown 86 of 86, combo 79 of 79, extinguisher 86 of 86; tests `test_planner_room_{burst,lockdown,combo,extinguisher}.py`. Grid rows (caution 1.5, limit 200000) in that branch's board_planners_v3: leads over the reflex rule rooms 0-49 / 50-99: burst +0.333 [+0.279, +0.392] / +0.310; lockdown +0.328 [+0.240, +0.408] / +0.291; combo +0.253 [+0.214, +0.286] / +0.255; extinguisher +0.345 [+0.291, +0.402] / +0.304. Made to wait: all four below the reflex rule at 30 ticks (extinguisher rows still finishing). The planner's rows in the 3D room for the four tasks were launched by the main session at 11:48 (/scratch/.../dec18/planner_more/<task>_planner_sim_rooms_0.csv). Choices to review: lockdown forecasts no door until the alarm sounds (A138a); burst has no hedge before it shows (A138b); combo uses --alarm early (A138c); the extinguisher's spray is in the search with a local re-ignition model (A139), sprays offered only at the three most valuable items' cells, cheat planner's tables remade from a deep copy of the room after a spray; both written in `llm_notes/ASSUMPTIONS_planner_more.md` on that branch, not folded into ASSUMPTIONS.md. Cut fact: the extinguisher adds +0.0019 [0, +0.0052] over the same planner on the fire task's identical rooms.

- 11:52 Relayed request from the laptop (bridge:session_01Betzc6ZDL24fDgUyVaWmVd, quoting CR: "is this less or more than fire? if less, do till fire"): remake the rooms 50-99 planner and cheat planner rows of flood, alarm, wind, people, glass at --limit 200000 (the setting settled on rooms 0-49, where no plan was cut off), into new files named `*_rooms_50_limit_200000.csv`; the limit-20000 rows stay. Ten runs started 11:52, rows under /scratch/.../dec18/rooms50_limit200000/. Also 11:52 to 11:58: the six finished checklist files (people, alarm, wind, timed, fire, glass) sent to the laptop as text, one per message, for the web page.
- 11:55 Burst and lockdown: the planner in the 3D room equals the grid version in 50 of 50 rooms each (0.9354, 0.8887); filed on della-planner-more. Combo and extinguisher 3D rows still running.

- 12:02 Full test suite on della-release-prep at 9d377aa: 498 passed in 958 s, 0 failed (488 before plus the new alarm, people, timed, wind and glass plan-against-room tests; log /scratch/.../dec18/release_suite/full_suite_9d377aa.log).
- 11:56 to 12:00 Rooms 50-99 at limit 200000, side by side with the stored limit-20000 rows (planner minus reflex rule, 95 % paired interval): alarm +0.2292 [+0.1837, +0.2778] to +0.2311 [+0.1861, +0.2786] (one room, 66, changed; 2 rooms had been cut off); flood +0.3153 [+0.2702, +0.3649] both, no room changed; wind +0.1207 [+0.0167, +0.2149] both, no room changed, 11 zeros stay; people +0.2042 [+0.1472, +0.2622] both, no room changed although 14 rooms had hit the 20000 cap. No verdict changes. Cheat planner: alarm 0.9492 to 0.9507, flood 0.9399 both, wind 0.8957 both. Glass still running. Files `board_planners_v3/<task>_{careful,known}_rooms_50_limit_200000.csv`; the 20000 rows stay. Combo 3D rows: 50 of 50 equal the grid version (0.5773), filed on della-planner-more.

- 12:06 Glass rooms 50-99 at limit 200000: planner +0.3487 [+0.2496, +0.4360] at both limits, no room changed (15 rooms had hit the 20000 cap), the five zero rooms stay; cheat planner 0.9608 to 0.9652. All ten reruns filed in `board_planners_v3/*_rooms_50_limit_200000.csv`. Verdict over the five tasks: no lead changes by more than 0.002; wind stays at 0.12 on rooms 50-99.

- 12:10 The planner in the 3D room equals the grid version in 50 of 50 rooms for all four new tasks: burst 0.9354, lockdown 0.8887, combo 0.5773, extinguisher 0.9429 (`board_planners_v3/<task>_planner_sim_rooms_0.csv` on della-planner-more). The extinguisher's made-to-wait rows are still finishing (280 of 300). The seven new checklist files (burst, lockdown, combo, bench, maze, cupboard, people_walking) sent to the laptop as text.

- 12:13 Laptop (relaying CR's "all activity allowed till all tasks at same level of fire") asked for six more free items. Started: (a) hidden room and people walking made to wait, rooms 0 to 49, reflex rule beside; (b) maze cart 5 on rooms 50 to 99 beside cart 6 (default untouched); (c) search-step counters for maze, hidden room, people walking, falling object with a no-change test, then largest plan per task; (d) paper-only drafts of the text a language model would read for the four grid tasks, `llm_notes/LM_TEXT_DRAFT_*.md`, no code. Helpers in wt_maze3d, wt_grid3d, wt_release.

- 12:19 Falling object condition 8 (commit 7c95fde on della-grid-tasks-3d): a search-step counter, one step = one command played forward in a model room; largest plan 844 steps (search A), 1715 (search B), 7228 (cheat planner) on rooms 0 to 49; 150 of 150 rows unchanged with the counter on; 62 tests passed. New numbers. Decided without CR: the step unit; bench_plan.py's optional steps argument.

- 12:19 Extinguisher made to wait, all 300 rows filed (commit 206f645 on della-planner-more): lead over the reflex rule +0.3263 / +0.2490 / +0.1936 / +0.0720 / -0.1436 / -0.3077 at 2 / 5 / 10 / 20 / 30 / 50 ticks, below the reflex rule from 30 ticks; log has no error line. The extinguisher checklist regenerated and sent. New numbers: the 30 and 50 tick rows (the rest were in the partial set).

- 12:21 Four paper drafts of the text a language model would read, `llm_notes/LM_TEXT_DRAFT_{falling_object,maze,hidden_room,people_walking}.md` (606 lines): opening paragraph in CR's words, room 0 at tick 0 with a drawn map and key, the lettered menu from the task's own command set, every number tied to a file and line, open questions for CR. Nothing wired into code, no model run. Decided without CR: every wording choice (listed in each file); written from each task's default settings. Not verified: the examples were typed by hand from the printed observation.

- 12:35 Maze tasks (five commits on della-maze-tasks-3d, head b7d48c7), all new numbers, grid version: (a) hidden room made to wait, rooms 0 to 49: planner 0.532 / 0.474 / 0.453 / 0.276 / 0.075 / 0.003 / 0.000 at 0 / 2 / 5 / 10 / 20 / 30 / 50 ticks a plan against the reflex rule's 0.301, below from 10 ticks; people walking: 0.817 / 0.811 / 0.751 / 0.735 / 0.640 / 0.514 / 0.417 against 0.694, below from 20 ticks a command (`results/maze_3d/{cupboard,people}_waiting_board_rooms_0.csv`). (b) Maze cart 5 on rooms 50 to 99: lead +0.226 [0.188, 0.265] beside cart 6's +0.098 [0.066, 0.131]; default cart 6 untouched (`maze_cart5_board_rooms_50.csv`). (c) Search-step counters in the three searches (one step = one command played forward inside plan): largest plan maze 38050 (cheat 57842), hidden room 50643 (cheat 47440), people walking 25928 (cheat 6263); rows unchanged 100 of 100 each; 42 + 117 tests passed. Checklists regenerated (conditions 4, 7, 8). Decided without CR: the wait through the design files' own thinkers in mode stand (per plan for the hidden room, per command for people walking); the step unit. Waits for CR: the cart speed; people walking cut 2 beside the new waiting rows; rooms 100 to 149.

- 12:39 Filing only (laptop's request): the 90 model-row folders of `~/fastenough_wt_seven/.../firelab_sim/` that were in no branch copied unchanged into `fastenough/research/fire/results/firelab_sim/` (commit 60fd164; 117 rows files, 6198 rows; games stay out of git per A84, copied into the worktree only); the 89 folders already in a branch are identical to the collaborator's copy. List in `llm_notes/MODEL_ROWS_FILED_DEC18.md`. Decided without CR: games copied into the worktree but not committed; the small check folders (`*_reflex_check3`, `jev_keycheck_dec11`) copied too.

## Running (12:39)
Nothing. Every finished item is committed on its branch (della-release-prep, della-grid-tasks-3d, della-maze-tasks-3d, della-planner-more); nothing pushed.

## Running (12:35)
Nothing.

## Running (12:13, all finished by 12:35)
- maze3d helper (waiting rows, cart 5, step counter), wt_maze3d, logs `/scratch/gpfs/TSILVER/cr7998/dec18/maze3d_more/`

## Running (launched 10:12, all finished by 12:10 except the extinguisher waiting rows)
- Eight subagents (copies of Claude), one per item, two writers never in the same files:
  wind, glass, alarm, people (a person to bring out), timed items: in ~/fastenough_wt_release, no commits of their own.
  planner for extinguisher, combo, burst, lockdown: ~/fastenough_wt_planner (branch della-planner-more), commits there.
  falling object in 3D: ~/fastenough_wt_grid3d (branch della-grid-tasks-3d), commits there.
  maze, hidden room, people walking in 3D: ~/fastenough_wt_maze3d (branch della-maze-tasks-3d), commits there.
  Logs and rows of long runs: /scratch/gpfs/TSILVER/cr7998/dec18/<item>/. Their common brief is in the session scratchpad.

## Next
- Test suite result; then wind and glass; alarm; person; timed; falling object 3D; maze 3D; planner for the four
  remaining tasks; fire's 4 rooms; checklist files.

## Waits for CR
- Everything that costs money (no model run was made). Rooms 100 to 149 of people walking and the hidden room: not played.
- A person has played: nobody can do this for her (every task).
