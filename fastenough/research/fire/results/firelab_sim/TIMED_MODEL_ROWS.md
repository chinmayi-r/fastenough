# Timed items: the model rows (filed Dec 18, 2026, from Della)

One line per folder under `fastenough/research/fire/results/firelab_sim/`. Only the `rows_*.csv` files are kept (the
`games/` jsonl stay out of git). Mean = mean of the `sim` column over the rooms; dollars = the sum of `cost_usd`;
date = the newest rows file's time on Della (EST). "Paused" = `--call-time declared --seconds-per-call 0` (the room
stands still while the model thinks, nothing is charged); "declared 0.15 s" = the same with 0.15 s charged per call
(2 ticks); "real speed" = `--call-time measured` (the call's own seconds are charged, 10 ticks a second); the
first-option control takes option A of the menu with no model. RRARA version 1 = the reflex rule in front, the model
checking behind (`rrara1`, "free" = the checker's time is not counted, "strict" = it is). The reflex rows in a folder
are the reflex rule played in the same rooms by the same run (deterministic). The Nov 30 Opus runs have no reflex
row of their own; the reflex rule on rooms 0 to 49 scores 0.5619 in every folder that has one (`jev_paused_timed`,
`jev_real_timed`, `rrara1_jev_timed`, `think_timed_0s`) and in `results/tasks/timed_rooms_0/timed_0*.csv`, so 0.5619
is the reflex mean for those rooms. Source trees: Nov 30 runs copied from `~/fastenough` (commit b669583), Dec 10
runs from `~/fastenough_wt_c8a16fe` (commit c8a16fe); the folders marked "was here" were already in this worktree
and are byte-identical to the sources.

| folder | agent | model | thinking time | rooms | mean | dollars | date (Della) | commit | reflex mean |
|---|---|---|---|---|---|---|---|---|---|
| `timed_opus_3rooms` | model, every command | claude-opus-5-5 | declared 0.15 s a call (23.3 calls a room; real 1.73 s a call) | 0-2 | 0.7799 | 0.5086 | 2026-11-30 17:27 | b669583 | none in folder |
| `timed_opus_rooms_0` | model, every command | claude-opus-5-5 | declared 0.15 s a call (21.7 calls a room; real 1.83 s a call) | 0-49 | 0.8051 | 8.0356 | 2026-11-30 18:05 | b669583 | 0.5619 (from `jev_paused_timed`) |
| `timed_opus_measured_3rooms` | model, every command | claude-opus-5-5 | real speed (9.7 calls a room, 24.3 s standing, 247 ticks) | 0-2 | 0.3601 | 0.2604 | 2026-11-30 20:09 | b669583 | none in folder |
| `timed_opus_measured_rooms_0` | model, every command | claude-opus-5-5 | real speed (10.6 calls a room, 24.0 s standing, 245 ticks) | 0-49 | 0.4908 | 4.6348 | 2026-11-30 20:33 | b669583 | 0.5619 (from `jev_paused_timed`) |
| `timed_rrara1_opus_3rooms` | rrara1, free | claude-opus-5-5 | real speed (11.3 calls a room) | 0-2 | 0.4852 | 0.3766 | 2026-11-30 20:10 | b669583 | none in folder |
| `timed_jev_3rooms` (was here) | model, every command | jev | real speed (21.3 calls a room, 3.4 s standing) | 0-2 | 0.6132 | 0.0039 | 2026-11-30 17:23 | b669583 | none in folder |
| `timed_jev_rooms_0` (was here) | model, every command | jev | real speed (18.2 calls a room, 2.6 s standing, 37 ticks) | 0-49 | 0.6504 | 0.0564 | 2026-11-30 17:23 | b669583 | 0.5619 (from `jev_paused_timed`) |
| `timed_first_option_3rooms` (was here) | first option, no model | none | declared 0.15 s a call | 0-2 | 0.6700 | 0 | 2026-11-30 17:23 | b669583 | none in folder |
| `timed_first_option_rooms_0` (was here) | first option, no model | none | declared 0.15 s a call | 0-49 | 0.6414 | 0 | 2026-11-30 17:23 | b669583 | 0.5619 (from `jev_paused_timed`) |
| `jev_paused_timed` | model, every command | jev | paused (0 s charged; 20.8 calls a room, real 2.3 s) | 0-49 | 0.6465 | 0.0642 | 2026-12-10 22:28 | c8a16fe | 0.5619 |
| `jev_real_timed` | model, every command | jev | real speed (18.7 calls a room, 2.2 s standing, 28.5 ticks) | 0-49 | 0.6386 | 0.0578 | 2026-12-10 23:30 | c8a16fe | 0.5619 |
| `rrara1_jev_timed` | rrara1, free | jev | real speed (10.3 calls a room) | 0-49 | 0.5578 | 0.0373 | 2026-12-10 22:35 | c8a16fe | 0.5619 |
| `think_timed_0s` | model, every command | claude-opus-5-5 | paused (0 s charged; 26.1 calls a room, real 36.3 s a room) | 0-49 | 0.7961 | 8.7674 | 2026-12-10 23:07 | c8a16fe | 0.5619 |
| `timed_jev_rooms_50` (was here) | model, every command | jev | real speed (18.3 calls a room, 35 ticks) | 50-99 | 0.6582 | 0.0570 | 2026-12-10 22:10 | c8a16fe | none in folder (reflex on 50-99: 0.6192, `results/tasks/timed_rooms_50/timed_050.csv`) |
| `timed_first_option_rooms_50` (was here) | first option, no model | none | declared 0.15 s a call | 50-99 | 0.6266 | 0 | 2026-12-10 22:10 | c8a16fe | none in folder (0.6192 as above) |
| `timed_rrara1_jev_3rooms` (was here) | rrara1, free | jev | real speed | 0-2 | 0.5593 | 0.0022 | 2026-12-10 22:10 | c8a16fe | none in folder |
| `timed_rrara1_jev_free_rooms_0` (was here) | rrara1, free | jev | real speed (10.4 calls a room) | 0-49 | 0.5540 | 0.0374 | 2026-12-10 22:10 | c8a16fe | none in folder (0.5619) |
| `timed_rrara1_jev_free_rooms_50` (was here) | rrara1, free | jev | real speed (10.6 calls a room) | 50-99 | 0.6189 | 0.0387 | 2026-12-10 22:10 | c8a16fe | none in folder (0.6192) |
| `timed_rrara1_jev_strict_rooms_0` (was here) | rrara1, strict | jev | real speed (10.3 calls a room) | 0-49 | 0.5560 | 0.0373 | 2026-12-10 22:10 | c8a16fe | none in folder (0.5619) |

Notes.
- The "was here" rows_*.csv files in `~/fastenough_wt_c8a16fe` carry a Dec 10 22:10 time because the worktree was made
  then; the Nov 30 copies of the same files in `~/fastenough` are byte-identical.
- Dollars in all: Opus 8.0356 + 4.6348 + 8.7674 + 0.5086 + 0.2604 + 0.3766 = 22.58; Jev 0.47 in all.
- For the checklist (condition 10): small fast model at real speed 0.6386 to 0.6504 (rooms 0 to 49) and 0.6582
  (rooms 50 to 99); strong model paused 0.7961 (Dec 10, c8a16fe) and 0.8051 at a declared 0.15 s (Nov 30, b669583);
  strong model at real speed 0.4908, below the reflex rule's 0.5619. The planner on what is shown scores 0.8902 on the
  same rooms (`results/tasks/timed_rooms_0/planners_0*.csv`), above every model row.
