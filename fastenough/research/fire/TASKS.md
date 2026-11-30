# More tasks in the lab room: the alarm and the glass

First built in thinking-fast-hazard (`firelab/`, not committed there) and moved here on Nov 26, 2026; the measurements below were made with that copy, which is the same code under the old names.

Written Nov 25, 2026. Both sit on level 2 of the fire task and keep everything it has: the room, the partition with its doorway, the fire, the items, the bag, the safe strip and the score (value banked / value at the start). Room `n` of either task has the same fire and the same items as room `n` of the fire task; the new parts come from their own random streams.

| task | gymnasium id | in code |
|---|---|---|
| fire (as before) | `firelab/FireLab3D-l2-v0` | `FireLab3DEnv(level=2)` |
| alarm | `firelab/FireLab3D-alarm-v0` | `FireLab3DEnv(level=2, task="alarm")` |
| glass | `firelab/FireLab3D-glass-v0` | `FireLab3DEnv(level=2, task="glass")` |
| wind | `firelab/FireLab3D-wind-v0` | `FireLab3DEnv(level=2, task="wind")` |
| flood | `firelab/FireLab3D-flood-v0` | `FireLab3DEnv(level=2, task="flood")` |
| people | `firelab/FireLab3D-people-v0` | `FireLab3DEnv(level=2, task="people")` |
| extinguisher | `firelab/FireLab3D-extinguisher-v0` | `FireLab3DEnv(level=2, task="extinguisher")` |

Sections 1 to 5 are the alarm and the glass (Nov 25). Section 6 is the four tasks added on Nov 26: wind, flood, people
and the extinguisher. Section 7 compares every agent on all seven tasks (rooms 0-49 and 50-99), with an oracle
as the upper reference. Section 8 is the change to the extinguisher that section 7 called for.

## 1. The alarm: a deadline you do not know at the start (`fastenough/tasks/fire/alarm.py`)

- Each room draws a hidden deadline tick, uniform in [100, 300]. The range is part of the rules and is shown; the draw is not.
- 30 ticks before the deadline the alarm goes off (a sound or a flashing light, `signal`; for now this is only a label, since the grid task has no audio or image). From then on the agent knows the deadline exactly.
- At the deadline the doorway in the partition shuts for good (`effect="door"`). A robot on the far side can no longer reach the safe strip, so its bag is as good as lost. If the robot is standing in the doorway at the deadline, the door waits until it steps out.
- Option `effect="end"`: the episode ends at the deadline instead, and the bag is lost.
- The fire is unchanged and passes the shut door (the fire never depends on the robot or the door, which is what the planners assume).
- Observation (`Session.observe()["alarm"]`): `on`, `since`, `deadline` and `ticks_to_deadline` (None until the alarm sounds), `passed`, `door_open`, `door_cells`, and the public rules `earliest`, `latest`, `warning`, `effect`, `signal`. The full state vector (for `set_state`) does hold the deadline; agents read the interface, which hides it.

## 2. The glass: pieces on the floor that hurt to walk on (`fastenough/tasks/fire/glass.py`; glass or small Lego pieces, Liane's idea)

- 12 floor cells have pieces, never under an item, the robot's start or the safe strip.
- Each step onto a cell with pieces costs 15 health (fire costs 2 per tick, so one step is like 7.5 ticks in fire). Standing still on it does not hurt again; stepping off and back on does. At health 0 the episode ends and the bag is lost, as in fire.
- A sweep clears one cell in 6 ticks, done from that cell or one next to it; the robot stands still while sweeping.
- So the robot can walk around (longer), sweep (ticks) or step on the pieces (health).
- Walking commands keep off glass by default. Adding `"glass"` at the end of a command allows it, taking the fewest pieces and then the fewest cells: `("get", 3, "glass")`, `("home", True, "glass")`.
- New commands: `("clear", (i, j))` walks into reach and sweeps; `("sweep", (i, j))` or `("sweep",)` sweeps from where the robot is.
- Observation: `obs["glass"]` = `cells`, `damage`, `sweep_ticks`, `reach`, `steps_on`, `swept`, `home_over_glass`. Each item also has `over_glass` = {`cells_away`, `pieces`} for the route that may step on glass. The menu (`Session.legal`) offers a glass route only where no glass-free one exists, plus `clear` for the three nearest pieces. On the text map, glass shows as `g`.

The program API version is now `"2"`. Programs written for version 1 still run unchanged on all three tasks.

## 3. Files

- New: `fastenough/tasks/fire/alarm.py`, `fastenough/tasks/fire/glass.py`, `fastenough/research/fire/run_tasks.py` (runner for agents that need no model, clock off), `fastenough/tasks/fire/tests/test_alarm_glass_rules.py`, `fastenough/tasks/fire/tests/test_tasks.py`.
- Changed: `tasks/fire/env.py` (settings, door, pieces, damage, sweep job, state), `types.py` (types Alarm and Glass, job "sweep"), `skills.py` (glass routes, `sweep`, `clear`), `interface.py` (observation, flags, menu, commands), `text.py` (what a model is told; map), `__init__.py` (ids), `validate.py` (`--task`).
- The fire task is unchanged: same vector, same scores (the reflex scores 0.598 on rooms 0 to 49, as in NOTES.md). In fastenough: the 159 tests there pass, plus 37 new ones (196).

## 4. Measurements: rooms 0 to 49, 8 items, clock off, no model (della-tridao, Nov 25)

Score = mean over the 50 rooms. Gap = minus the reflex on the fire task (0.598), same rooms, with a 95 % bootstrap interval.

**First version, glass anywhere (`fastenough/research/fire/results/tasks/rooms_0_49_della_tridao.csv`).** The reflex just walked around the glass: 0.573, gap -0.025 [-0.069, +0.012], within noise. That is why the doorway pieces were added (`doorway=True`, now the default). This setting is the `glass_nodoor` row below.

**Rule ablations (`fastenough/research/fire/results/tasks/ablations_rooms_0_49_della_tridao.csv`, `fastenough/research/fire/scripts/tasks_ablations.sh`).** Agents:
- `reflex_alarm`: after the alarm, nothing from beyond the doorway, and home first with a load.
- `reflex_step`: walks over glass when nothing else gets there.
- `reflex_sweep`: sweeps the pieces in the way first.

Alarm (main: deadline 100 to 300, warning 30, the door shuts):

| setting | reflex | reflex_alarm | reflex trapped / reflex_alarm trapped |
|---|---|---|---|
| main | 0.501 (gap -0.097) | 0.533 (-0.065) | 13 / 2 |
| no warning (0) | 0.501 | 0.504 (-0.094) | 13 / 11 |
| long warning (60) | 0.501 | 0.561 (-0.037) | 13 / 0 |
| early deadline (50 to 150) | 0.467 (-0.131) | 0.503 (-0.095) | 12 / 0 |
| late deadline (200 to 400) | 0.593 (-0.005) | 0.598 (0.000) | 2 / 0 |
| the episode ends at the deadline | 0.450 (-0.148) | 0.452 (-0.146) | |

Random scores 0.01 to 0.05 in every alarm setting.

Glass (main: 12 pieces including the 2 doorway cells, 15 health per step, sweep 6 ticks):

| setting | reflex (walks around only) | reflex_step | reflex_sweep | deaths, reflex_step |
|---|---|---|---|---|
| main | 0.458 (gap -0.139) | 0.584 (-0.014) | 0.564 (-0.034) | 2 |
| no doorway pieces | 0.573 (-0.025) | 0.599 (+0.001) | 0.599 (+0.001) | 0 |
| damage 5 | 0.458 | 0.588 (-0.010) | 0.564 | 0 |
| damage 40 | 0.458 | 0.455 (-0.143) | 0.564 (-0.034) | 25 |
| 30 pieces | 0.429 (-0.168) | 0.538 (-0.060) | 0.532 (-0.065) | 9 |
| slow sweep (20 ticks) | 0.458 | 0.584 | 0.579 (-0.019) | 2 |

Random scores 0.06 to 0.14 in every glass setting (it never steps on glass, so it stays on the safe side more).

Reading:
- **Alarm.** How much it costs depends on when the deadline can fall: from nothing (late) to -0.13 (early). The warning time decides whether a fast rule helps: with no warning it cannot, and with 60 ticks it recovers most of the loss. When the deadline simply ends the episode, the rule cannot help at all; only knowing roughly when the deadline will come can. The settings that leave the most for thinking are "ends at the deadline", "early", and "no warning".
- **Glass.** The doorway pieces make the glass matter: -0.14 for the reflex that only walks around. But a one-line change to the rule (step, or sweep) gets almost all of it back. Which of the two is right depends on the damage: at 40 health a step, stepping kills the robot in half the rooms and sweeping is right; at 5, stepping is right. So the agent has a real choice, but the best simple rule is already close to the fire task's score. The question that matters, how far a thinking agent can get above the best rule, needs a planner that knows the glass, and there is none yet.

## 5. Model agents (della-tridao, Nov 25, through Terry's gateway; `fastenough/research/fire/scripts/tasks_models.sh`)

Main settings. Rows and saved games (games not in git) in `fastenough/research/fire/results/firelab_sim/tasks_opus_<task>/` and `tasks_haiku_<task>/`; logs in `fastenough/research/fire/results/tasks/models/logs/`.

The first try ran 8 processes at once and got a 429 from the gateway within a minute; it was stopped and its partial output moved to `trash/stopped_429_nov25/` on della. The second ran one chain per task (two at once) and waits out a 429 (`FIRELAB_RATE_RETRIES`, 60 s doubling to 600 s); no 429 came.

**Opus before every command** (`claude-opus-5-5`, effort low, 0.15 s declared per call). Gap = Opus minus the agent in the same rooms, 95 % bootstrap interval:

| task | rooms | Opus | reflex | gap | best fast rule | gap | health ran out | calls per room | dollars |
|---|---|---|---|---|---|---|---|---|---|
| alarm | 0 to 14 | 0.640 | 0.467 | +0.173 [+0.063, +0.287] | reflex_alarm 0.510 | +0.130 [-0.004, +0.243] | 6 | 21.0 | 4.30 |
| glass | 0 to 6 (cap reached) | 0.620 | 0.465 | +0.154 [-0.156, +0.415] | reflex_step 0.497 | +0.123 [-0.067, +0.321] | 2 | 33.9 | 5.34 |

- Alarm: Opus beats the plain reflex clearly, and the best fast rule almost clearly (the interval just touches 0). It scored 0 in one room (13).
- Glass: the 5.40-dollar cap stopped it after 7 rooms (34 calls a room), so the interval is too wide to say anything. It scored 0 in room 6.
- The same rooms on the fire task give the reflex 0.575 (rooms 0 to 14) and 0.497 (0 to 6). There is no Opus run on the fire task in these rooms here, so it is not known how much of Opus's lead is the new rules and how much it would have anyway.

**Liane's method.** Haiku played the training rooms 100 to 109 (alarm 0.316, glass 0.322; 0.07 dollars).

- **First try: no program.** Opus wrote in two rounds per task, and all four replies stopped at `max_tokens`: the whole 16 000 output tokens went to thinking, with no code written (2.03 dollars; `fastenough/research/fire/results/tasks/compiled/`).
- **Second try** (`fastenough/research/fire/scripts/tasks_compile_rerun.sh`, `FIRELAB_WRITER_MAX_TOKENS=40000`, the same Haiku games; `fastenough/research/fire/results/tasks/compiled_v2/`). All four replies ended normally and passed the audit. Round 1 used about 31 000 output tokens, round 2 about 13 000; 3.34 dollars.

| task | round 1, rooms 110-119 | round 2, rooms 110-119 | reflex, 110-119 | chosen |
|---|---|---|---|---|
| alarm | 0.533 | 0.643 | 0.588 | round 2 |
| glass | 0.596 | 0.480 | 0.474 | round 1 |

The chosen program on rooms 0 to 49 (no model calls; about 1 to 2 ms a decision; no illegal commands or exceptions):

| task | program | vs reflex | vs best fast rule | vs the fire-task reflex, same rooms | health ran out |
|---|---|---|---|---|---|
| alarm | 0.581 | 0.501, +0.079 [+0.022, +0.139] | reflex_alarm 0.533, +0.047 [-0.005, +0.104] | 0.598, -0.017 [-0.071, +0.037] | 0 |
| glass | 0.643 | 0.458, +0.185 [+0.134, +0.237] | reflex_step 0.584, +0.059 [+0.020, +0.101] | 0.598, +0.045 [+0.007, +0.085] | 7 |

- Glass: the program beats every fast rule, and even the reflex on the fire task in the same rooms. So part of its lead is a better plan in general, not only how it handles glass. It also runs out of health in 7 rooms.
- Alarm: the program beats the plain reflex, and is level with the best fast rule (the interval touches 0).
- On the rooms Opus played, Opus is a little ahead: alarm rooms 0-14, program 0.588 against Opus 0.640; glass rooms 0-6, program 0.598 against 0.620. The program costs nothing per room; Opus cost 0.29 (alarm) and 0.76 (glass) dollars a room.

Spent in all: about 15.5 dollars (Opus 9.64, writer 2.03 + 3.34, Haiku 0.07, the stopped first try under 0.50).

## 6. Four more tasks: wind, flood, people, extinguisher (Nov 26)

Each keeps the room, the items and the score; room `n` has the same items as room `n` of the fire task. Their random
streams: fire `default_rng(room)`, items `[room, 1]`, glass 2, alarm 3, wind 4, flood 5, people 6, extinguisher 7.
Program API version 3 (`PROGRAM_API.md` section 7).

**Wind (`fastenough/tasks/fire/wind.py`).** The fire spreads `strength` (3) times faster downwind and 3 times slower
upwind; sideways as before. Each tick, each burning cell throws an ember 3 cells downwind with chance 0.01 (over walls
and the partition), lighting the cell where it lands (added after the first measurements, below). The robot sees the
wind now. At a hidden tick in [100, 300] it turns to one of the other three directions. The draws are the fire task's (one uniform per cell per tick), so with strength 1 the fire is
exactly the fire task's (tested). The question it asks: which items are about to burn, and what to do before the turn.

**Flood (`fastenough/tasks/fire/flood.py`).** Water spreads from a leak (p 0.02 per wet neighbour per tick, never
into walls or burning cells). Wet floor never catches fire. The robot moves 2 times slower while standing in water,
and an item in water loses 1 % of its starting value per tick. Routes take the quickest way, wading as little as they
can. The question: water costs time and value, but it also stops the fire, and it keeps changing the quickest route.

**People (`fastenough/tasks/fire/people.py`).** One person lies beyond the partition, worth 12 (the 8 items are worth
about 30 together). Helping them up takes 20 ticks, only with an empty bag. Then the robot walks 2 times slower and
picks nothing else until it banks. A person in fire loses 5 % of their value per tick (items 2 %). A person is kept as
one more item, so the score is unchanged in form: value banked / value at the start, people included. The question:
the person first (the reflex: the most valuable thing first) or the items that are burning now.

**Extinguisher (`fastenough/tasks/fire/extinguisher.py`).** One extinguisher on a free cell within 2 cells of the
robot's start. Taking it takes 5 ticks; it does not use the bag. A spray, aimed at a cell up to 2 cells away, takes 8
ticks and puts out the 5 x 5 around it for good (those cells are burnt out: they never burn again and hurt nothing). 3 charges. The fire now
depends on the robot, which the fire task's planners do not model. The question: is spraying worth the time, and
where (on an item, or to open a way).

Files: new `wind.py`, `flood.py`, `people.py`, `extinguisher.py` and `tests/test_more_tasks.py` (30 tests) in
`fastenough/tasks/fire/`, and `fastenough/research/fire/scripts/more_tasks_ablations.sh`. Changed: `fire.py` (the
spread rule takes the wind's factors and the wet cells; unchanged without them), `items.py` (people, water),
`env.py`, `types.py`, `skills.py` (time-aware routes in water; `take`, `spray`, `fetch`, `douse`), `interface.py`
(version 3), `text.py`, `__init__.py`, and `run_tasks.py` (the fast-rule variants below). The whole suite: 226 tests
pass.

Fast-rule variants in `run_tasks.py`, one per task, each a one-line change to the reflex:
- `reflex_wind`: an item the fire is blowing towards counts double.
- `reflex_wet`: an item in water or next to it counts double.
- `reflex_items_first`: people only once no item is left (the plain reflex goes for the person first).
- `reflex_spray`: an item that is burning or cut off by fire is sprayed first (or the first fire on the way to it),
  while charges last.
- `reflex_guard`: takes the extinguisher first; then, before each fetch, sprays the fire within 2 cells of the most
  valuable item on the floor.

### Measurements: rooms 0 to 49, clock off, no model (della-tridao, Nov 26)

**First settings** (wind without embers; the extinguisher anywhere, 3 x 3). `fastenough/research/fire/results/tasks/more_ablations/`
(3 250 rows, `scripts/more_tasks_ablations.sh`, which pins these settings). Score = mean
over the 50 rooms. Gaps are paired by room, with a 95 % bootstrap interval. The reflex on the fire task scores 0.598 in
the same run, as before; with a wind of strength 1 the reflex scores exactly that in every room (the check that the
fire is unchanged). Random scores 0.01 to 0.04 everywhere.

| setting | reflex | reflex vs the fire task | the variant | variant vs reflex |
|---|---|---|---|---|
| wind, main (strength 3, turn 100-300) | 0.583 | -0.015 [-0.066, +0.037] | reflex_wind 0.533 | -0.050 [-0.104, -0.007] |
| wind, steady (never turns) | 0.589 | -0.009 | 0.551 | -0.037 |
| wind, strong (6) | 0.554 | -0.044 [-0.099, +0.010] | 0.547 | -0.007 |
| wind, early turn (50-150) | 0.570 | -0.028 | 0.541 | -0.029 |
| flood, main (spread 0.02, slow 2, 1 %/tick) | 0.526 | -0.072 [-0.119, -0.029] | reflex_wet 0.500 | -0.026 [-0.061, +0.004] |
| flood, slow spread (0.01) | 0.591 | -0.007 | 0.574 | -0.017 |
| flood, fast spread (0.04) | 0.375 | -0.223 [-0.274, -0.173] | 0.329 | -0.046 [-0.081, -0.014] |
| flood, deep (slow 4) | 0.459 | -0.139 [-0.193, -0.088] | 0.428 | -0.031 |
| flood, items not hurt by water | 0.578 | -0.020 | 0.553 | -0.025 |
| people, main (1 person worth 12, beyond the door) | 0.339 | -0.258 [-0.333, -0.182] | reflex_items_first 0.423 | +0.084 [+0.013, +0.155] |
| people, cheap (6) | 0.425 | -0.173 | 0.495 | +0.070 [+0.029, +0.115] |
| people, precious (24) | 0.402 | -0.196 | 0.329 | -0.073 [-0.154, +0.010] |
| people, two | 0.232 | -0.366 | 0.329 | +0.097 [+0.042, +0.150] |
| people, not slowed (slow 1) | 0.506 | -0.092 | 0.423 | -0.082 [-0.143, -0.016] |
| people, anywhere | 0.466 | -0.132 | 0.450 | -0.016 |
| extinguisher, main (3 charges, 3 x 3, 8 ticks) | 0.598 | 0.000 (never uses it) | reflex_spray 0.586 | -0.012 [-0.032, +0.001] |
| extinguisher, 1 / 10 charges | 0.598 | 0.000 | 0.587 / 0.587 | -0.011 / -0.011 |
| extinguisher, 5 x 5 | 0.598 | 0.000 | 0.595 | -0.003 |
| extinguisher, slow spray (20 ticks) | 0.598 | 0.000 | 0.585 | -0.013 |

In the people task the score counts a person as value only; people saved by the reflex: 32 of 50 rooms (main), 0 by
reflex_items_first.

Reading:
- **People** is the clearest new task. Who to take first is a real choice, and the right answer flips with the rules:
  items first is better when the person is worth little or there are two of them; the person first is better when they
  are precious or do not slow the robot. Neither fixed rule is good everywhere, which is the kind of choice that should
  reward thinking. Note the score here trades a person against items by value alone.
- **Flood** costs the reflex clearly (-0.07 main, -0.22 with fast water), and the obvious rule (rescue wet items first)
  makes it worse, not better. So the loss is there, but no fast rule recovers it yet; what would is open.
- **Wind** and the **extinguisher** change little as set. The reflex in wind loses within noise (-0.015), as the first
  glass version did, and the simple wind rule is worse. Using the extinguisher in the simple way costs a little time and
  wins nothing. Both may need stronger settings (or a planner that models them) before they test thinking. The wind's
  strongest setting (6) costs only -0.04.

**Stronger settings for wind and the extinguisher** (`fastenough/research/fire/results/tasks/more_stronger/`, 2 250 rows,
`scripts/more_tasks_stronger.sh`). The first settings barely changed the score, so: embers for the wind, and for the
extinguisher a place by the start, a 5 x 5 spray, and a rule that uses it before the fire arrives (`reflex_guard`).

| setting | reflex | reflex vs the fire task | variants vs reflex |
|---|---|---|---|
| wind, embers 0.005 | 0.529 | -0.069 [-0.123, -0.014] | reflex_wind -0.042 [-0.095, +0.000] |
| **wind, embers 0.01 (now the main setting)** | 0.505 | -0.093 [-0.158, -0.029] | reflex_wind -0.033 [-0.085, +0.013] |
| wind, embers 0.02 | 0.487 | -0.111 [-0.177, -0.045] | reflex_wind -0.018 |
| wind, embers 0.01, strength 6 | 0.480 | -0.118 [-0.185, -0.053] | reflex_wind +0.006 |
| wind, embers 0.01, sideways 0.5 | 0.597 | -0.001 | reflex_wind -0.006 |
| extinguisher anywhere, 3 x 3 (first main) | 0.598 | 0.000 | reflex_spray -0.012; reflex_guard -0.020 [-0.075, +0.034] |
| extinguisher by the start, 3 x 3 | 0.598 | 0.000 | reflex_spray +0.012 [-0.002, +0.029]; reflex_guard +0.014 [-0.015, +0.043] |
| **extinguisher by the start, 5 x 5 (now the main setting)** | 0.598 | 0.000 | reflex_spray +0.013 [-0.017, +0.045]; **reflex_guard +0.042 [+0.006, +0.082]** |
| extinguisher by the start, 3 x 3, 1 charge | 0.598 | 0.000 | reflex_spray +0.006; reflex_guard +0.010 |
| extinguisher by the start, 3 x 3, 10 charges | 0.598 | 0.000 | reflex_spray +0.011; reflex_guard +0.010 |

Reading, with the new main settings:
- **Wind** now costs the reflex clearly (-0.09): embers jump the partition and light fires ahead of the front, which
  cuts routes and reaches items the plain spread would not. The obvious rule (fetch what the fire is blowing at)
  still does not help, so what would is open, as for the flood.
- **Extinguisher**: the reflex never uses it, so it scores as in the fire task. Using it before the fire arrives
  (guarding the most valuable item) gains +0.04; using it only once an item is already cut off gains little. So the
  extinguisher rewards looking ahead, which is what the task is for. (But see section 8: in this setting one spray at
  the start could put the whole fire out, so the setting was changed.)

## 7. All seven tasks side by side (della-tridao, Nov 26)

Every agent on every task in its main setting (the extinguisher after section 8), on rooms 0-49 and on rooms 50-99.
No setting was chosen on rooms 50-99, and the compiled programs never saw them (they learned from rooms 100-109 and
were checked on 110-119). Clock off. In brackets: the paired gap to the reflex on the same rooms, with a 95 %
bootstrap interval.

- **reflex**: most valuable item first, bank after every pick, never into fire.
- **best fast rule**: the better of the task's one-line variants of the reflex (section 4 and section 6). The fire
  task's two (`run_tasks.py`, added Nov 27): `reflex_ratio` fetches the item with the most value per cell walked
  (0.603 and 0.634, no gain), and `reflex_batch` picks up any item within 3 cells before going home.
- **compiled program**: Liane's method. Haiku plays 10 rooms, Opus writes a program from those games (two rounds, the
  better on rooms 110-119 is kept), and the program plays with no model. Scripts: `scripts/tasks_compile_rerun.sh`
  (alarm, glass; folder `results/tasks/compiled_v2`) and `scripts/more_tasks_compiled.sh` (fire and the other four;
  `results/tasks/compiled_more`, the fire task run with `TASKS=fire` on Nov 27).
- **oracle** (`oracle.py`, `scripts/oracle_all_tasks.sh`): a room is deterministic, so at every decision the oracle
  replays the room from reset, tries every command on the menu followed by the reflex (and by the task's fast rule),
  and keeps the best. It knows the room's future (the alarm's time, the wind's turn, where the water goes), so it is
  not an agent that could exist; it measures how much there is to gain by looking ahead. It is not the best possible
  play either, so its gap to the reflex is a lower bound on that.

### All 100 rooms (0-99) in one table

| task | random | reflex | best fast rule | compiled program | oracle |
|---|---|---|---|---|---|
| fire | 0.05 | 0.61 | reflex_batch 0.68 (+0.06 [+0.03, +0.09]) | 0.68 (+0.07 [+0.04, +0.10]) | 0.84 (+0.23 [+0.20, +0.26]) |
| alarm | 0.05 | 0.55 | reflex_alarm 0.57 (+0.03 [+0.01, +0.04]) | 0.58 (+0.03 [-0.00, +0.07]) | 0.82 (+0.27 [+0.23, +0.31]) |
| glass | 0.15 | 0.46 | reflex_step 0.60 (+0.13 [+0.09, +0.18]) | 0.63 (+0.16 [+0.13, +0.20]) | 0.82 (+0.36 [+0.32, +0.40]) |
| wind | 0.02 | 0.52 | reflex_wind 0.48 (-0.03 [-0.07, -0.01]) | 0.61 (+0.09 [+0.06, +0.12]) | 0.73 (+0.22 [+0.19, +0.25]) |
| flood | 0.02 | 0.52 | reflex_wet 0.51 (-0.01 [-0.04, +0.01]) | 0.59 (+0.07 [+0.04, +0.09]) | 0.76 (+0.24 [+0.21, +0.27]) |
| people | 0.02 | 0.37 | reflex_items_first 0.43 (+0.06 [+0.02, +0.11]) | 0.59 (+0.22 [+0.18, +0.27]) | 0.63 (+0.26 [+0.22, +0.31]) |
| extinguisher | 0.05 | 0.61 | reflex_spray 0.61 (-0.00 [-0.01, +0.01]) | 0.70 (+0.09 [+0.06, +0.12]) | 0.89 (+0.28 [+0.24, +0.32]) |

The two blocks apart:

### Rooms 0-49

| task | random | reflex | best fast rule | compiled program | oracle |
|---|---|---|---|---|---|
| fire | 0.041 | 0.598 | reflex_batch 0.675 (+0.077 [+0.040, +0.120]) | 0.693 (+0.095 [+0.053, +0.139]) | 0.826 (+0.228 [+0.187, +0.272]) |
| alarm | 0.046 | 0.501 | reflex_alarm 0.533 (+0.032 [+0.009, +0.058]) | 0.581 (+0.079 [+0.022, +0.138]) | 0.808 (+0.307 [+0.252, +0.363]) |
| glass | 0.141 | 0.458 | reflex_step 0.584 (+0.125 [+0.059, +0.190]) | 0.643 (+0.185 [+0.134, +0.239]) | 0.810 (+0.351 [+0.294, +0.410]) |
| wind | 0.019 | 0.505 | reflex_wind 0.473 (-0.033 [-0.087, +0.014]) | 0.615 (+0.110 [+0.070, +0.153]) | 0.731 (+0.226 [+0.183, +0.270]) |
| flood | 0.015 | 0.526 | reflex_wet 0.500 (-0.026 [-0.061, +0.004]) | 0.583 (+0.057 [+0.022, +0.092]) | 0.762 (+0.236 [+0.199, +0.276]) |
| people | 0.019 | 0.339 | reflex_items_first 0.423 (+0.084 [+0.014, +0.154]) | 0.585 (+0.246 [+0.180, +0.311]) | 0.614 (+0.274 [+0.215, +0.335]) |
| extinguisher | 0.041 | 0.598 | reflex_guard 0.601 (+0.003 [-0.028, +0.035]) | 0.702 (+0.104 [+0.059, +0.154]) | 0.905 (+0.307 [+0.254, +0.363]) |

### Rooms 50-99

| task | random | reflex | best fast rule | compiled program | oracle |
|---|---|---|---|---|---|
| fire | 0.063 | 0.627 | reflex_batch 0.677 (+0.050 [+0.006, +0.096]) | 0.668 (+0.041 [+0.009, +0.076]) | 0.854 (+0.227 [+0.181, +0.275]) |
| alarm | 0.048 | 0.595 | reflex_alarm 0.613 (+0.018 [+0.005, +0.035]) | 0.583 (-0.011 [-0.055, +0.032]) | 0.827 (+0.232 [+0.191, +0.276]) |
| glass | 0.154 | 0.467 | reflex_sweep 0.614 (+0.147 [+0.092, +0.201]) | 0.609 (+0.142 [+0.096, +0.188]) | 0.837 (+0.370 [+0.310, +0.433]) |
| wind | 0.017 | 0.528 | reflex_wind 0.491 (-0.037 [-0.076, -0.001]) | 0.606 (+0.078 [+0.038, +0.119]) | 0.737 (+0.209 [+0.172, +0.247]) |
| flood | 0.024 | 0.514 | reflex_wet 0.513 (-0.002 [-0.028, +0.024]) | 0.588 (+0.073 [+0.032, +0.117]) | 0.762 (+0.247 [+0.203, +0.291]) |
| people | 0.030 | 0.400 | reflex_items_first 0.445 (+0.045 [-0.023, +0.113]) | 0.599 (+0.199 [+0.135, +0.267]) | 0.655 (+0.255 [+0.194, +0.318]) |
| extinguisher | 0.063 | 0.627 | reflex_spray 0.631 (+0.004 [-0.011, +0.019]) | 0.701 (+0.073 [+0.033, +0.117]) | 0.885 (+0.257 [+0.208, +0.310]) |

Reading:
- **There is a lot to gain by looking ahead on every task**: the oracle beats the reflex by 0.21 to 0.37 on both
  blocks of rooms. Every task is far from solved by the fast rule.
- **The compiled program beats the reflex on six of the seven tasks, on rooms it never saw** (fire, glass, wind,
  flood, people and the extinguisher on both blocks; the alarm only on 0-49). It closes about a third to two thirds of the gap to the
  oracle; on people it gets close to the oracle (0.60 against 0.65 on 50-99).
- **The obvious fast rule is not the same as thinking.** On wind and flood the one-line rule that reacts to the new
  hazard does not help (or hurts), while the compiled program gains +0.06 to +0.11. On glass the fast rule (walk
  around or sweep the pieces) is as good as the program.
- **The alarm is the weakest task**: the reflex loses little to it on rooms 50-99 (0.595 against the fire task's
  0.627), and the program's lead on 0-49 does not carry over. The deadline needs to bite harder.
- **On the fire task itself one simple rule does as well as the compiled program**: picking up nearby items before
  going home (`reflex_batch`) gains +0.08 and +0.05, the program +0.10 and +0.04. So most of what the program gains on
  the fire task is batching, not looking ahead; on the new tasks it gains well beyond the obvious rule. The other
  tasks' rules all bank after every pick, so batching might help there too; not measured yet.
- Model agents (Opus every command) played only the alarm (rooms 0-14) and the glass (rooms 0-6), section 5: 0.640 and 0.620.

Costs (Terry's gateway): the fire task's program 1.27 dollars; the four new tasks' programs about 8 dollars in all (Haiku games 0.04 dollars per task, the
rest Opus writing), including the extinguisher twice (before and after section 8). The oracle and the no-model
agents cost CPU only (the oracle about 1 to 17 minutes per room, people the slowest).

## 8. The extinguisher, changed (Nov 26)

In its first main setting (extinguisher by the start, 5 x 5 spray, cells put out for good) the extinguisher task was
too easy for the wrong reason: the fire starts as one cell and grows slowly, so one spray at the very start puts it
out for good and nothing ever burns. The compiled program found this (0.9997 on rooms 0-49) and so did the oracle
(0.99). That measures whether an agent finds one trick, not whether it looks ahead.

The change (`ExtinguisherRules.source_burns`, default True): the cell where the fire started never goes out, and
floor put out is floor again, so it can catch fire again from a burning neighbour. A spray now buys time or opens a
route; it cannot end the fire. Programs see `source` and `regrows` in `obs["extinguisher"]`; the text says so too.
`run_tasks.py --ext-for-good` gives the first setting back; `scripts/more_tasks_ablations.sh` and
`scripts/more_tasks_stronger.sh` pass it, so they still measure what section 6 reports.

Rerun with `scripts/extinguisher_source.sh` (rooms 0-99: the no-model agents, the oracle, and Liane's method from new
Haiku games). The first setting's results are kept, not deleted, in folders ending in `_forgood`
(`results/tasks/all_tasks_rooms_0_forgood`, `all_tasks_rooms_50_forgood`, `oracle_forgood`,
`compiled_more/extinguisher_forgood`).

| extinguisher, rooms 0-49 | reflex | best fast rule | compiled program | oracle |
|---|---|---|---|---|
| first setting (put out for good) | 0.598 | reflex_guard 0.640 | 1.000 | 0.993 |
| **now (the source keeps burning)** | 0.598 | reflex_guard 0.601 | 0.702 | 0.905 |

Now the reflex's guarding rule no longer helps, the program gains +0.10 (+0.07 on rooms 50-99) by taking the
extinguisher and spraying once to four times per room, and the oracle shows +0.31 still to gain: a task for
looking ahead, as intended.

## 9. Not done yet

- Make the alarm bite harder (an earlier or less announced deadline) and measure again.
- Opus on glass: rooms 7 to 14 (about 6 dollars) for a usable interval. No model agent has played wind, flood,
  people or the extinguisher yet.
- (Done in section 10: batching in every fast rule and as the oracle's base.)
- The oracle is one strong rollout policy, not the optimum; a deeper search (two commands ahead) would tighten it.
- The planners and the rule check (`gate.py`, `planner.py`, `thinkers.py`) know only the fire task. `run_rooms.py`
  plays the new tasks only with `--no-board`; `run_tasks.py` plays the agents that need no model.

## 10. Batching, a fair oracle, and programs taught by the planner (della-tridao, Nov 27-28)

Three changes, all on rooms 0-99, main settings, clock off (the extinguisher in its section 8 setting):

1. **Batching in every fast rule** (`run_tasks.py`, agent `<rule>+batch`, class `Batching`;
   `scripts/batch_rules.sh`). Before walking home with the bag, the rule first picks up any item within 3 cells
   (Manhattan) of the robot, never a person. It is a wrapper, so every rule of every task gets it unchanged otherwise.
2. **The fair oracle** (`oracle.py --samples 4`, class `FairOracle`). At each decision it tries every command in 4
   imagined futures and keeps the best mean. Each future replays the room's true past and draws afresh what is not yet
   known: the fire's, the wind's and the flood's random draws, the alarm's time if it has not sounded, and the wind's
   turn if it has not turned. It knows nothing a program could not know, unlike the oracle, which replays the one true
   future. Its bases (the rules that finish each imagined future) are the task's batched rules
   (`scripts/oracle_fair.sh`, `bases()`).
3. **Programs taught by the planner** (`compile.py --teacher planner`; `more_tasks_compiled.sh` with
   `TEACHER=planner`). The fair oracle played training rooms 100-109 and saved its games, with the score it
   expected per decision. Opus then wrote programs from those games instead of Haiku's, with the same 2 rounds,
   validation rooms 110-119 and test rooms 0-99 as before. Cost: 14.92 dollars through Terry's gateway (fire 1.40,
   alarm 2.57, glass 2.84, wind 1.78, flood 1.45, people 2.74, extinguisher 2.14). Some 429s were waited out, and there
   were no other errors. The best rounds were 2, 2, 2, 1, 2, 2 and 1 in that order.

The oracle was also rerun with the batched rules as its bases (`results/tasks/oracle_batch/`). Results are in
`results/tasks/{oracle_fair,oracle_batch,planner_games,compiled_planner}/`.

### Rooms 0-99, mean score

"Best rule" and "best batched rule" are the best of the task's rules on these same rooms, so they are picked on the
test rooms and are a little optimistic.

| task | reflex | best rule | best batched rule | compiled (Haiku) | compiled (planner) | fair oracle | oracle | oracle (batched bases) |
|---|---|---|---|---|---|---|---|---|
| fire | 0.613 | 0.676 reflex_batch | 0.676 reflex+batch | 0.681 | 0.698 | 0.836 | 0.840 | 0.850 |
| alarm | 0.548 | 0.573 reflex_alarm | 0.637 reflex_alarm+batch | 0.582 | 0.616 | 0.686 | 0.818 | 0.826 |
| glass | 0.463 | 0.596 reflex_step | 0.627 reflex_step+batch | 0.626 | 0.730 | 0.740 | 0.823 | 0.834 |
| wind | 0.517 | 0.482 reflex_wind | 0.554 reflex+batch | 0.611 | 0.662 | 0.682 | 0.734 | 0.739 |
| flood | 0.520 | 0.506 reflex_wet | 0.564 reflex+batch | 0.585 | 0.693 | 0.729 | 0.762 | 0.767 |
| people | 0.370 | 0.434 reflex_items_first | 0.480 reflex_items_first+batch | 0.592 | 0.532 | 0.562 | 0.634 | 0.646 |
| extinguisher | 0.613 | 0.611 reflex_spray | 0.676 reflex+batch | 0.701 | 0.739 | 0.864 | 0.895 | 0.908 |

### Paired gaps, same rooms (mean, bootstrap 95%)

| task | planner − Haiku | planner − best batched rule | fair oracle − its base | oracle (batched) − fair oracle | oracle (batched) − oracle |
|---|---|---|---|---|---|
| fire | +0.017 [-0.001, +0.037] | +0.022 [-0.011, +0.056] | +0.172 [+0.143, +0.202] | +0.014 [-0.007, +0.035] | +0.009 [-0.004, +0.023] |
| alarm | +0.034 [+0.009, +0.060] | -0.020 [-0.056, +0.016] | +0.087 [+0.030, +0.139] | +0.140 [+0.090, +0.194] | +0.008 [-0.004, +0.021] |
| glass | +0.104 [+0.073, +0.136] | +0.103 [+0.059, +0.149] | +0.089 [+0.037, +0.137] | +0.093 [+0.052, +0.140] | +0.010 [-0.002, +0.024] |
| wind | +0.051 [+0.029, +0.074] | +0.107 [+0.072, +0.145] | +0.099 [+0.059, +0.135] | +0.057 [+0.027, +0.092] | +0.005 [-0.010, +0.022] |
| flood | +0.107 [+0.051, +0.159] | +0.128 [+0.073, +0.182] | +0.171 [+0.142, +0.199] | +0.038 [+0.017, +0.060] | +0.006 [-0.007, +0.018] |
| people | -0.061 [-0.089, -0.033] | +0.052 [+0.020, +0.083] | +0.042 [+0.006, +0.076] | +0.083 [+0.055, +0.113] | +0.011 [-0.001, +0.024] |
| extinguisher | +0.037 [+0.012, +0.062] | +0.063 [+0.028, +0.099] | +0.180 [+0.151, +0.210] | +0.044 [+0.023, +0.067] | +0.014 [-0.003, +0.030] |

"Its base" is the base rule the fair oracle reports for that room (`base_score` in its csv).

### What it shows

- **Batching helps every task's fast rule**, by 0.03 to 0.07 over the best rule without it. Fire already had it, as
  `reflex_batch`. On the alarm the batched
  rule (0.637) beats both compiled programs.
- **The planner is a better teacher than Haiku** on 6 of 7 tasks. The gain is clear on alarm, glass, wind, flood and
  the extinguisher, and within noise on fire. People is the exception (-0.061), where the fair oracle itself is weak
  (0.562, and 0.471 on the training rooms). The planner-taught program beats the best batched rule everywhere except
  the alarm (-0.020, within noise).
- **The compiled program comes close to its teacher.** It trails the fair oracle by only 0.01-0.05 on glass, wind,
  flood and people. On fire, alarm and the extinguisher the gap stays 0.07-0.14, so the search does things the
  program did not capture.
- **How much knowing the future is worth** (oracle − fair oracle) depends on the task. It is nothing on fire (+0.014),
  where the fire's random spread barely matters to a searcher. It is largest on the alarm (+0.140), where the deadline
  is the hidden thing. Glass and people sit at about +0.09. So part of the oracle's lead over every fast method on
  these tasks is information no program can have.
- **Batched bases add only about 0.01 to the oracle**, so the old oracle numbers in section 7 stand.

### Run time

Rooms 0-99 per task, seconds per room, mean (max). The fair oracle took fire 534 (1083), alarm 2400 (5945),
glass 3554 (8452), wind 723 (1989), flood 1689 (3349), people 4279 (15715) and extinguisher 2055 (6637). The batched
oracle took 152 to 1569 per room. The whole run took about 5.5 hours with 180 jobs, on a machine shared with another
user.

## 11. Timed items: things that rise, hold and go off on clocks nobody can read exactly (`fastenough/tasks/fire/timed.py`; CR, Nov 30)

Task 3 of the list, "objects that spoil". Id `firelab/FireLab3D-timed-v0`, task name `timed`. There is no fire in this task.
The design and its checklist are in `llm_notes/TIMED_ITEMS_SPEC.md`; the build is in `llm_notes/DESIGN.md`, chunks 12a to 12d.

**Rules.** Room n has the fire task's floor, item cells and item values. Five of the eight items are on a clock:

| kind | phases, ticks at nominal speed | worth, if its clock stops now | its clock stops | in a room |
|---|---|---|---|---|
| bake | rise 120, hold 40, burn 20 | $v f^2$, then $v$, then $v(1-f)$, then 0 | when picked | 3 |
| ferment | rise 140, hold 80, sour 80 | as bake | when banked: it runs on in the bag | 2 |
| plain | none | $v$ | | 3 |

- $v$ is the item's value and $f$ the share of the present phase that is done.
- Every clock runs faster or slower than nominal, and its speed drifts. All of it is drawn at reset from stream 8.
- An agent sees, for each item, the phase, the share done, and a range of ticks until each phase ends. The truth is inside the range about 80 % of the time, and never under 1/2.8 or over 2.8 times the nominal time left.
- The twin setting, `--timed-exact`, has the same clocks and shows the exact times.
- One new word: `("get", k, "ready")` walks to item k, waits there while it rises, then picks it.

**Fast rules** (`run_tasks.py`). All bank after every pick. All but the reflex wait by a rising item.

| agent | fetches first |
|---|---|
| `reflex` | the item worth most now; picks on arrival |
| `reflex_ready` | the item worth most at its best |
| `reflex_near` | the nearest item |
| `reflex_soon` | the item that ends soonest |
| `reflex_rate` | the most value per tick left |
| `reflex_errands` | anything that is not rising, then as `reflex_soon` |

- "Ends" and "ticks left" are the middle of the shown range to the item being worth nothing. No rule reads the clock itself.
- The row field `plain_share` is the score of fetching the plain items and nothing else.

**Run.** `python -m fastenough.research.fire.run_tasks --task timed --agents random reflex reflex_ready reflex_near reflex_soon reflex_rate reflex_errands --first 0 --rooms 50 --out <file>`

**Numbers.** NOT RUN on rooms 0 to 49. The oracle and the fair oracle are NOT RUN. One room only, room 0, on the laptop on Nov 30. One room is not a result:

| agent | score | ticks | timed items banked | their value, of 18 |
|---|---|---|---|---|
| random | 0.000 | 500 | 0 | 0.0 |
| plain items only | 0.438 | | 0 | 0.0 |
| `reflex` | 0.484 | 314 | 1 | 1.5 |
| `reflex_ready` | 0.688 | 370 | 1 | 8.0 |
| `reflex_near` | 0.534 | 461 | 3 | 3.1 |
| `reflex_soon` | 0.469 | 500 | 4 | 6.0 |
| `reflex_rate` | 0.698 | 494 | 3 | 8.3 |
| `reflex_errands` | 0.438 | 425 | 2 | 0.0 |

- Room 0's clocks are fast: its three bake items are worth nothing by ticks 109, 165 and 169, against 180 at nominal speed.

**The three conditions, on the grid version** (`python -m fastenough.design.timed_grid`, Nov 30; rooms 0 to 49, clock off, thinking time not charged, starting settings). The board's reflex equals the simulator's in 50 of 50 rooms.

| agent | mean score | gap to the reflex, 95 % interval |
|---|---|---|
| random, in the simulator | 0.003 | |
| reflex | 0.562 | |
| planner that sees only the ranges, 8 drawn futures | 0.917 | +0.355, +0.307 to +0.404 |
| planner that knows every end time | 0.959 | +0.398, +0.351 to +0.444 |

- The planners have not been played in the simulator yet.

**The fast rules in the simulator**, rooms 0 to 49 (`results/tasks/timed_rooms_0`, laptop, Nov 30): random 0.003, reflex 0.562, `reflex_ready` 0.626, `reflex_rate` 0.601, `reflex_near` 0.479, `reflex_soon` 0.411, `reflex_errands` 0.409, plain items only 0.361.

**The planners in the simulator**, rooms 0 to 49 (`results/tasks/timed_rooms_0/planners_0*.csv`, laptop, Nov 30; `python fastenough/research/fire/scripts/timed_summary.py`). Thinking time not charged.

| agent | simulator | board | rooms with the same score |
|---|---|---|---|
| `planner_shown` | 0.890 | 0.890 | 50 of 50 |
| `planner_shown_bag1` | 0.728 | 0.728 | 50 of 50 |
| `planner_known` | 0.959 | 0.959 | 50 of 50 |

- A decision took 0.11 s on average and 0.78 s at most.
- With thinking time charged before every command, on the board: 0.826 at 0.5 s, 0.755 at 1 s, 0.619 at 2 s, 0.448 at 3 s, 0.275 at 5 s, 0.024 at 10 s. The reflex is 0.562.

**Held-out rooms 50 to 99** (Nov 30; `results/tasks/timed_rooms_50`). No rule or number was looked at on these rooms before.

| agent | rooms 0 to 49 | rooms 50 to 99, held out | where |
|---|---|---|---|
| random | 0.003 | 0.005 | simulator |
| reflex | 0.562 | 0.619 | board and simulator, equal in 50 of 50 both times |
| reflex that waits | 0.626 | 0.648 | simulator |
| rule: soonest first, bag of 3 | 0.581 | 0.596 | board |
| planner on what is shown, bank after every pick | 0.728 | 0.740 | board |
| planner on what is shown, plans once | 0.834 | 0.847 | board |
| planner on what is shown | 0.890 | 0.905 | board and simulator, equal in 50 of 50 both times |
| planner, 8 drawn futures | 0.917 | 0.919 | board |
| planner with exact times | 0.959 | 0.965 | board |

- Gap, planner on what is shown minus reflex: +0.328 (+0.282 to +0.378) on rooms 0 to 49, +0.286 (+0.243 to +0.331) on rooms 50 to 99. Ahead in 49 and in 48 of 50 rooms.
- Thinking charged before every command, rooms 50 to 99: 0.780 at 1 s, 0.614 at 2 s, 0.446 at 3 s, 0.299 at 5 s. Rooms 0 to 49 had 0.755, 0.619, 0.448, 0.275. The reflex is 0.619 there, so the planner is level with it at 2 s on both sets.
- Planning once, rooms 50 to 99: 0.842, 0.825, 0.859, 0.861 at 1, 2, 3, 5 s. Flat, as on rooms 0 to 49.
- **What does not carry over:** the reflex that waits. It was ahead of the reflex by 0.064 (+0.017 to +0.110) on rooms 0 to 49 and is ahead by 0.029 (-0.009 to +0.068) on the held-out rooms. The simple rules are behind the reflex there (-0.024 and -0.034, intervals hold zero).

**Other settings, tried on the grid version** (`python -m fastenough.design.timed_settings`, Nov 30, rooms 0 to 49). The task itself is the first row and was not changed.

| setting | reflex | planner on what is shown | gap, 95 % interval | exact times | not knowing costs | plan once | shown, 2 s charged | full marks with exact times |
|---|---|---|---|---|---|---|---|---|
| the task as it is | 0.562 | 0.890 | +0.328, +0.282 to +0.378 | 0.959 | 0.069 | 0.834 | 0.619 | 16 of 50 |
| calmer clocks, $\sigma = 0.25$ | 0.554 | 0.920 | +0.365, +0.328 to +0.401 | 0.951 | 0.031 | 0.890 | 0.650 | 12 |
| wilder clocks, $\sigma = 0.85$ | 0.596 | 0.860 | +0.265, +0.218 to +0.314 | 0.965 | 0.105 | 0.795 | 0.617 | 20 |
| short holds: bake 20, ferment 40 | 0.497 | 0.840 | +0.343, +0.305 to +0.380 | 0.924 | 0.085 | 0.751 | 0.582 | 3 |
| long holds: bake 80, ferment 160 | 0.682 | 0.925 | +0.243, +0.197 to +0.288 | 0.996 | 0.072 | 0.857 | 0.670 | 42 |
| fast rise: bake 60, ferment 70 | 0.531 | 0.881 | +0.350, +0.318 to +0.380 | 0.938 | 0.056 | 0.852 | 0.580 | 6 |
| slow rise: bake 200, ferment 240 | 0.660 | 0.901 | +0.242, +0.196 to +0.285 | 0.988 | 0.087 | 0.780 | 0.626 | 29 |
| fewer timed items: 2 bake, 1 ferment | 0.699 | 0.929 | +0.230, +0.196 to +0.267 | 0.990 | 0.061 | 0.893 | 0.662 | 39 |
| more timed items: 4 bake, 3 ferment | 0.483 | 0.813 | +0.330, +0.284 to +0.377 | 0.901 | 0.087 | 0.757 | 0.529 | 1 |

