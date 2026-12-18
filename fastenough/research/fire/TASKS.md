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

## 11. Two composed tasks, and the plan after the Dec 1 meeting

### Why

At the Dec 1 meeting (Tom, Chinmayi, Liane) Liane proposed tasks that need both kinds of thinking: most of the time a
fast program is enough, but sometimes something new happens and only a slow reasoner handles it. The question is not
fast against slow, but when it is worth spending time. Tom asked a related question: is it easier to learn *when*
to call a slow model (routing) than to learn *what* to do (planning)? These two tasks are made for that question.

### The tasks (`env.py` `COMPOSED`, `flood.py` `onset`; tests in `tasks/fire/tests/test_composed_tasks.py`)

- **combo**: the alarm, the glass and the people at once, with each one's usual settings. Their fast rules pull
  against each other. The alarm says hurry. A person is slow to help up and slow to walk with. The doorway glass
  makes the only way home cost health. A rule written for one hazard is wrong about the other two.
- **burst**: the fire task, room for room and draw for draw, until a pipe bursts at a hidden tick between 100 and
  300. From then on it is the flood task, with the leak where the pipe burst. Until the burst the robot is told
  nothing: `obs["task"]` is "fire", and there is no flood key, no `in_water` and no line in the task text. A
  program written from fire games has never seen water. The burst's tick and cell come from a stream of their own
  (`[room, 6]`), so the fire, the items and the flood task do not change. The fair oracle redraws both while the
  pipe has not burst.

### Fast rules, rooms 0-49 (laptop, Dec 1; `results/tasks/composed/`)

Mean score, and the paired gap to the reflex in the same rooms (bootstrap 95%).

| combo | mean | − reflex | deaths |
|---|---|---|---|
| reflex | 0.325 | | 0 |
| reflex+batch, reflex_alarm+batch | 0.328 | +0.003 [-0.001, +0.008] | 0 |
| reflex_alarm, reflex_items_first | 0.325 | +0.000 | 0 |
| reflex_step (+batch) | 0.226 | -0.098 [-0.176, -0.021] | 2 |
| random | 0.078 | -0.247 | 5 |

| burst | mean | − reflex | deaths |
|---|---|---|---|
| reflex_batch | 0.577 | +0.051 [+0.018, +0.079] | 0 |
| reflex_wet+batch | 0.546 | +0.020 [-0.041, +0.074] | 0 |
| reflex | 0.526 | | 0 |
| reflex_wet | 0.500 | -0.026 [-0.061, +0.004] | 0 |
| random | 0.015 | -0.511 | 6 |

- **combo is hard, and no single-hazard rule helps.** The reflex keeps 0.325, about half of what it keeps on each
  hazard alone (alarm 0.55, glass 0.46, people 0.37 on rooms 0-99). The doorway glass stops it from crossing, so it
  quits early with full health. The glass rule that steps on the glass crosses, but then meets the alarm and the
  slow people, and does worse on average (-0.098) with a wide spread. Every rule is wrong about two of the three
  hazards, so there is a lot of room for a program or a planner.
- **burst costs the fire task's rules about 0.07** (the reflex keeps 0.598 on these rooms in the fire task, and
  0.526 here). The rule that looks at water does not help, because before the burst there is nothing to look at.
  Batching still helps (+0.05).
- The oracles, the programs and rooms 50-99 are in section 12.

### Experiments planned (Dec 1)

| # | experiment | what it answers | who |
|---|---|---|---|
| 1 | **Thinking time against score.** Opus plays with each decision charged a fixed time (0, 1.5, 5, 15, 30 s; it has to be played again, since a slower robot meets other states). The compiled program (about 0 s) and the fair oracle are drawn on the same plot | Tom's question: a smooth drop or a cliff, and where? From what time on does a program written beforehand beat Opus thinking live? | Liane |
| 2 | **Compile the router.** From the same recorded games Opus writes two programs: (a) one that decides what to do, as now; (b) one that decides when to stop and ask the slow planner, and otherwise runs the fast program. Clock on. Compared with: the program alone, the planner alone, Opus deciding live when to think, a separate router model, and a simple rule ("think when something new happens"). The fair oracle's expected score per command (`expected`, `rule_expected` in its games) says where thinking would have paid | Tom: is routing easier to learn than planning? Liane: one model that decides for itself, or a separate router? | Liane |
| 3 | **When a program breaks.** Programs from fire games play burst; programs from single-hazard games play combo; also rooms with more items or another layout | If the program breaks and the planner does not, that is the case for a router. The two composed tasks are this experiment's tasks | Liane (tasks with Chinmayi) |
| 4 | **Close the search gap on fire and the extinguisher** (0.14 below the fair oracle). Show Opus only the decisions where the program chose differently from the planner, then write again (DAgger-like, in code). About 15 dollars | Is the gap a limit of the method, or of one look at the games? | Liane |
| 5 | **A program that keeps learning.** Between episodes Opus gets the moments the program failed (new hazards included) and rewrites it; over time, does the system need the slow thinker less? | Liane's view of a model that manages other models and its own tools | Liane |
| - | The benchmark as standalone code others can use (Kaan is interested); LLMs as anytime planners (a cascade of models with shared context) | | Chinmayi |
| - | Liane's results (compiled programs, fair oracle) into the shared table, with the same column names | | Liane with Chinmayi |

Suggested order: 1 (small, cheap, a plot for the next meeting), then 3, then 2 (the main story), with 4 and 5 after.

## 12. Results of the Dec 1 experiments (della-tridao, Dec 1-2)

All five experiments of section 11 ran. (Alarm, combo and burst numbers here predate two fixes; section 13
replaces them.) Cost about 330 dollars: 316 for Opus playing live (experiment 1), 16 for
the writer calls (programs, rewrites, routers). Scripts: `scripts/composed.sh`, `thinking_time.sh`,
`keep_learning.sh`, `router.sh`; the plot is `scripts/thinking_time_plot.py`. Paired gaps are bootstrap 95%.

### The composed tasks, rooms 0-99 (`results/tasks/composed`, `oracle_fair`, `oracle_batch`, `compiled_planner`)

| agent | combo | − reflex | burst | − reflex |
|---|---|---|---|---|
| oracle (batched bases, knows the future) | 0.574 | +0.246 [+0.216, +0.276] | 0.848 | +0.328 [+0.291, +0.367] |
| program taught by the planner on the task | **0.468** | +0.140 [+0.100, +0.176] | **0.844** | +0.323 [+0.282, +0.366] |
| fair oracle K=4 | 0.394 | +0.066 [+0.014, +0.116] | 0.825 | +0.305 [+0.268, +0.342] |
| program of another task (experiment 3) | glass 0.429, alarm 0.334, people 0.333 | glass +0.101 | fire 0.680 | +0.160 [+0.128, +0.194] |
| best fast rule (`+batch`) | 0.331 | +0.002 | 0.564 | +0.044 [+0.020, +0.068] |
| reflex | 0.328 | | 0.520 | |

- **On both composed tasks the program beats the planner it learned from** (combo +0.07, burst +0.02). On combo
  the fair oracle is even below its own base rule (0.394 against 0.402): with four imagined futures it guesses the
  alarm's deadline badly, and the program, which saw many of the planner's games, averages those guesses out.
- **Experiment 3, does a program break on a new task?** Less than expected. The fire program plays burst at 0.680
  (0.698 on fire): water it has never seen costs it only 0.02, because it already avoids hazards it cannot read.
  On combo the glass program keeps most of its value (0.429), while the alarm and people programs fall to the
  reflex (0.33): they stop at the doorway glass. A program breaks where the new hazard blocks the one thing it does.

### Experiment 1: thinking time against score (`results/firelab_sim/think_*`, plot `results/tasks/plots/thinking_time.png`)

Opus plays live, each call charged a fixed time (the robot stands still while it thinks); rooms 0-49 of every task,
the program and the fair oracle on the same rooms. Mean score:

| seconds per call | 0 | 0.5 | 1.5 | 3 | 5 | 10 | 15 | 30 | program | fair oracle |
|---|---|---|---|---|---|---|---|---|---|---|
| fire | **0.877** | 0.803 | 0.683 | 0.394 | 0.126 | 0.022 | 0.006 | 0 | 0.698 | 0.820 |
| alarm | **0.746** | 0.654 | 0.561 | 0.287 | 0.135 | 0.011 | 0.006 | 0 | 0.592 | 0.665 |
| glass | 0.721 | 0.644 | 0.530 | 0.335 | 0.185 | 0.074 | 0.008 | 0 | 0.733 | **0.756** |
| combo | 0.371 | 0.317 | 0.248 | 0.201 | 0.137 | 0.032 | 0 | 0 | **0.432** | 0.402 |
| burst | **0.888** | 0.818 | 0.659 | 0.351 | 0.108 | 0.028 | 0 | 0 | 0.834 | 0.806 |

Opus minus the program, paired (bootstrap 95%):

| seconds per call | 0 | 0.5 | 1.5 |
|---|---|---|---|
| fire | +0.180 [+0.145, +0.215] | +0.105 [+0.055, +0.154] | −0.015 [−0.084, +0.046] |
| alarm | +0.153 [+0.101, +0.209] | +0.062 [−0.004, +0.125] | −0.031 [−0.110, +0.043] |
| glass | −0.012 [−0.057, +0.031] | −0.089 [−0.148, −0.040] | −0.204 [−0.274, −0.138] |
| combo | −0.061 [−0.116, −0.006] | −0.115 [−0.169, −0.057] | −0.184 [−0.248, −0.121] |
| burst | +0.053 [+0.028, +0.082] | −0.016 [−0.059, +0.022] | −0.176 [−0.243, −0.118] |

The first launch capped each process at 12 dollars, which stopped 71 rooms at 0 and 0.5 s; on Liane's word the cap
was removed and those rooms played again (`scripts/thinking_time_fill.sh`). Combo and burst were first run on 20
rooms; at 0 s the gap to the program could not be told from 0, so they were widened to 50 like the others.

- **Not a cliff at one point, but a steep drop between 1.5 and 5 seconds.** With free thinking Opus is the best
  agent on fire, alarm and burst (above the fair oracle). By 1.5 s it is level with the program on those three; by
  3 s it has lost half; at 10 s it keeps nothing.
- **On glass and combo the program wins even when thinking is free** (glass level at 0 s, combo −0.06): there the
  planner's many games taught the program more than Opus works out live. These are the tasks where the right move
  goes against the obvious one (step on the glass; leave the people for later).
- **Opus's real time per call is 3-9 seconds** (median by task; the gateway's 429 waits are not counted, the time
  is measured from the attempt that succeeded), where it scores 0.1-0.4. At its real speed the program written
  beforehand wins on every task, by 0.3 or more.
- Opus at 0 s often dies after banking everything (16 of 50 fire rooms end at health 0, with a mean score of 0.82
  there): once the job looks done it stops avoiding fire. It costs nothing in this score, but a real robot would care.

### Experiment 2: a router that decides when to think (`results/tasks/router/`, rooms 0-49)

The fire program (planner-taught) proposes each command; a router decides whether to stop for the fair oracle,
which costs `T` ticks of standing still. Score, paired gap to the program alone, and thinks per room:

| router | fire T=15 | burst T=15 | fire T=50 | burst T=50 | thinks (T=15 / 50) |
|---|---|---|---|---|---|
| never (the program alone) | 0.698 | 0.676 | 0.698 | 0.676 | 0 |
| new (think when something new happens) | 0.667 (−0.031) | 0.638 (−0.038) | 0.553 (−0.145) | 0.485 (−0.191) | 2 / 2 |
| compiled (Opus, from the critic's reviews) | 0.695 (−0.002) | **0.702 (+0.026)** | **0.613 (−0.084)** | **0.583 (−0.093)** | 3 / 1.5 |
| always | 0.702 (+0.005) | 0.683 (+0.007) | 0.261 (−0.437) | 0.230 (−0.446) | every decision |
| oracle (thinks where the planner gains, cost ignored) | 0.733 (+0.035) | 0.711 (+0.035) | 0.546 (−0.152) | 0.522 (−0.154) | 3 / 2.7 |

- **No router beats the program alone by a clear margin** (every interval at T=15 includes 0). Even the
  router that knows where thinking pays gains only +0.035 at T=15, because the program is already close to the
  planner on the decisions where it matters, and each think costs 1.5 s of fire.
- **The compiled router is the best router that does not cheat.** It is level with or above the program at T=15,
  and at T=50 it loses half of what the others lose (−0.08 against −0.15 to −0.44), with the fewest deaths (1).
  It learned mostly when *not* to think (the burst router: a budget of thinks (5 at T=15, 2 at T=50), never on a command that
  crosses fire, only before a `get` or `home`).
- **The "oracle" router is not an upper bound once thinking costs time**: it asks where the planner's choice is
  better, not whether it is better by more than the ticks spent. At T=50 the compiled router beats it.
- Tom's question, *is routing easier to learn than planning?* Here, from one writer call on 10 training rooms,
  the router learned something useful (to think rarely) and safe; the planning program learned more (it is most of
  the score). With a planner that costs 1.5-5 s a call, the right amount of thinking in these tasks is almost none.

### Experiments 4 and 5: the planner as a critic, and a program that keeps learning (`results/tasks/keep_learning/`)

Each round: the fair oracle reviews the program's first 25 decisions on 10 training rooms; Opus rewrites the
program from the decisions it disagreed with; the new program is tested on rooms 0-99 of both tasks.

| stream | round 0 | round 1 | round 2 | round 3 |
|---|---|---|---|---|
| fire → fire (exp. 4) | 0.698 | **0.634** | | |
| extinguisher → extinguisher (exp. 4) | 0.739 | 0.728 | | |
| fire → burst, on burst (exp. 5) | 0.680 | 0.744 | 0.752 | **0.759** |
| fire → burst, on fire (forgetting?) | 0.698 | 0.747 | 0.759 | **0.762** |
| glass → combo, on combo | 0.429 | 0.472 | 0.432 | **0.486** |
| glass → combo, on glass | 0.730 | 0.736 | 0.775 | **0.781** |
| share of decisions the planner disagrees with, fire → burst | 0.41 | 0.40 | 0.31 | 0.38 (final) |
| the same, glass → combo | 0.18 | 0.33 | 0.20 | 0.31 (final) |

- **Experiment 4: one look at the planner's disagreements did not close the gap.** On fire the rewrite is worse
  (0.634 against 0.698), on the extinguisher level. The planner's verdicts on 250 single decisions did not
  teach Opus the search; the program it had from the planner's whole games was better.
- **Experiment 5: on a new task, learning from the critic works and keeps going.** Over three rounds the fire
  program rises on burst from 0.680 to 0.759 (+0.08), the glass program on combo from 0.429 to 0.486, and **neither
  forgets**: both get better at their old task too (fire 0.762, glass 0.781, above any program before). The new hazards made Opus write more careful general rules.
- On burst the stream stays below the program taught by the planner's games on burst itself (0.759 against 0.844); on combo it passes it (0.486 against 0.468). The share of decisions where the planner disagrees falls only a little (burst
  0.41 → 0.31-0.38), so the slow thinker is needed less, not much less, after three rounds.
- One writer call per round and no repeats: the differences between rounds (±0.04) are about the size of the
  differences between two writes from the same prompt. Fire → fire round 1 (0.634) and fire → burst round 1 on
  fire (0.747) used the same kind of reviews and came out 0.11 apart.

### What it adds up to

1. Thinking time is a steep price: a strong model thinking live is the best agent only below about 1 s a call,
   and on two tasks not even then;
   at its real speed a program written beforehand from a planner's games wins on every task.
2. A program taught by the planner can exceed the planner (combo, burst): it averages the planner's noisy
   guesses over many games.
3. The program breaks less on a new hazard than expected; where it breaks, a few rounds of the planner's
   criticism fix it without forgetting.
4. Learning when to think is possible and safe but, in these tasks, the best answer it finds is "rarely".
   A task where a router clearly wins would need decisions where the program is badly wrong and thinking is
   cheap: the next thing to design.

## 13. Dec 2-3: two fixes, everything after them, and the rest of the Dec 1 list (della-tridao)

Cost about 450 dollars for sections 12 and 13 together: 346 for Opus playing live (experiment 1 and the real
clock), 47 for the language-model routers, 58 for the writer calls. Paired gaps are bootstrap 95%. All rows of
section 12 that touch alarm, combo or burst are replaced by this section.

### Two fixes, both found by Chinmayi's grid version, and one bug of ours

- **A124, the door (`env.py` `_clear_of_door`).** The alarm's door waited only for the robot's centre to leave the
  doorway; a robot whose base still overlapped it was shut in or pushed. Now the door shuts only when no part of the
  base (`BASE_HALF`, plus `DOOR_MARGIN`) touches the doorway box. Alarm and combo were played again (`door_fix.sh`).
- **A125, slow walking (`skills._drive`, `env.slow_now`).** A step in water or with a person in tow took about 15
  ticks while every agent was told 8 (`walk_ticks`). The drive now asks for `slow` times the distance left, so a wet
  or carrying step takes what the agents are told. Every stored result of flood, people, burst and combo (rules,
  oracles, programs, other rooms, routers on burst: 1,463 jobs) was played again with the same programs
  (`walk_fix.sh`, `walk_fix_jobs.py`). No program was rewritten.
- **`run_tasks` (fixed Dec 2).** The fast-rule runs of burst built new FloodRules and dropped the burst onset, so the
  "burst" rule rows of section 12 were really the flood task. They now replace the task's own rules.
- For Chinmayi: her grid version copied the old behaviour of both (door and walking), so it needs the same two fixes.

### The composed tasks again, rooms 0-99, gap to the reflex

| agent | combo | burst | lockdown |
|---|---|---|---|
| oracle (batched bases, knows the future) | 0.625 +0.297 | 0.851 +0.237 | 0.845 +0.256 |
| **program taught by the planner on the task** | **0.517** +0.189 [+0.157, +0.221] | **0.844** +0.230 | 0.801 +0.212 [+0.161, +0.260] |
| fair oracle K=4 | 0.480 +0.151 | 0.826 +0.212 | **0.821** +0.233 |
| program of another task | glass 0.446, alarm 0.334, people 0.333 | fire 0.688 +0.074 | fire 0.664 +0.075 |
| best fast rule | `reflex_step` 0.412 | `+batch` 0.672 | `reflex_alarm+batch` 0.653 |
| reflex | 0.328 | 0.614 | 0.589 |
| program − fair oracle | +0.038 [−0.007, +0.081] | +0.018 [−0.007, +0.044] | −0.021 [−0.062, +0.016] |

- After the fixes the program is still level with or above the planner it learned from on combo and burst, but the
  gaps are now within noise (section 12 had combo +0.07; the door bug hurt the fair oracle more than the program:
  it now scores 0.480, not 0.394).
- **Lockdown** (`env.py` `LOCKDOWN`): the fire task, but in half the rooms an alarm the robot was never told about
  sounds 60 ticks before the door shuts. Nothing in the observation says one may come. It was made so that knowing
  *when* to think pays: the program cannot plan for the alarm, the planner can once it sounds. It is the one task
  where the program is (slightly) below the fair oracle. The fire program, which never saw an alarm, keeps 0.664.

### Experiment 1, final: thinking time against score, 50 rooms everywhere (plot `results/tasks/plots/thinking_time.png`)

| seconds per call | 0 | 0.5 | 1.5 | 3 | 5 | 10 | 15 | 30 | **real clock** | program | fair oracle |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fire | **0.877** | 0.803 | 0.683 | 0.394 | 0.126 | 0.022 | 0.005 | 0 | 0.409 (3.3 s) | 0.698 | 0.820 |
| alarm | **0.744** | 0.702 | 0.537 | 0.377 | 0.204 | 0.044 | 0.004 | 0 | 0.335 (3.3 s) | 0.609 | 0.746 |
| glass | 0.721 | 0.644 | 0.530 | 0.335 | 0.185 | 0.074 | 0.008 | 0 | 0.315 (3.9 s) | 0.733 | 0.756 |
| combo | 0.450 | 0.421 | 0.342 | 0.230 | 0.137 | 0.038 | 0.006 | 0 | 0.207 (4.5 s) | **0.503** | 0.485 |
| burst | **0.887** | 0.843 | 0.683 | 0.402 | 0.153 | 0.022 | 0 | 0 | 0.452 (3.4 s) | 0.835 | 0.809 |
| lockdown | **0.851** | 0.794 | 0.618 | 0.326 | 0.102 | 0.020 | | | 0.305 (3.5 s) | 0.764 | 0.812 |

Opus − program, paired: at 0 s fire +0.180, alarm +0.135, burst +0.052, lockdown +0.087 (all above 0), glass
−0.012 (level), combo −0.053 [−0.102, −0.005]; at 0.5 s only fire and alarm are still above; at 1.5 s none is.

- **The real clock confirms the declared one.** Opus played with its real thinking time (`real_clock.sh`, time
  waiting for the gateway's 429s not counted) takes a median of 3.3-4.5 s a call and lands on the curve at that
  point on every task (the stars in the plot). So the curve is not an artefact of charging a made-up time.
- At its real speed Opus loses to the program by 0.27-0.46 on every task (lockdown −0.46 [−0.57, −0.34]), and dies in 40-50% of rooms (it stands
  in the fire while it thinks).
- 12 rooms stopped on a gateway timeout (burst 0 s rooms 32-39, lockdown 1.5 s rooms 36-39) and were played again
  (`thinking_time_fill.sh`, on Liane's word); the two burst model-router rooms (T50, rooms 3 and 22) likewise.

### Experiment 2, continued: language models as routers (`model_routers.sh`, `results/tasks/router/`, rooms 0-49)

Over the fire program, as in section 12. New: Opus or Haiku as the router, on the real clock (the robot stands
still while the router thinks). `model`: asked at each decision "the program's command now, or ask the planner?".
`self`: may also give its own command. Score, gap to the program alone:

| router | fire T15 | burst T15 | lockdown T15 | fire T50 | burst T50 | lockdown T50 |
|---|---|---|---|---|---|---|
| never (program alone) | 0.698 | 0.684 | 0.671 | 0.698 | 0.684 | 0.671 |
| compiled (Opus wrote it once) | −0.002 | **+0.029** | **+0.015** | **−0.084** | **−0.088** | **−0.098** |
| oracle (cost ignored) | +0.035 | +0.036 | +0.028 | −0.152 | −0.121 | −0.210 |
| new | −0.031 | −0.032 | −0.052 | −0.145 | −0.184 | −0.208 |
| always | +0.005 | +0.001 | −0.118 | −0.437 | −0.434 | −0.478 |
| Opus, model | −0.182 | −0.202 | −0.238 | −0.180 | −0.171 | −0.181 |
| Opus, self | −0.208 | −0.154 | −0.251 | −0.229 | −0.191 | −0.270 |
| Haiku, model | −0.342 | −0.355 | −0.402 | −0.301 | −0.252 | −0.301 |
| Haiku, self | −0.377 | −0.353 | −0.355 | −0.385 | −0.307 | −0.370 |

- **A language model asked live is the worst router, on every task.** It asks the planner rarely (0.2-1.3 times a
  room) but each of its own 5-6 calls a room costs 2.5 s (Opus) to 4 s (Haiku, slower through the gateway), 120-230
  ticks a room in all: more than the planner calls it saves. 8-42% of its rooms end with the robot dead (the
  compiled router: 0-2%).
- **The compiled router is again the best router that does not cheat**, and on lockdown (made for it) it is
  +0.015 [−0.026, +0.057]: within noise. Even the cheating oracle router gains only +0.03.
- So, on the question raised at the meeting: deciding *when* to think, live, costs as much as thinking; the only
  router that pays is one compiled beforehand, and it pays little.

### Route or plan: three writes from the same reviews (`route_or_plan.sh`, rooms 0-49)

The same critic reviews given to Opus three times, asked once for a rewritten program and once for a router.

| | fire: program | fire: router T15 | fire: router T50 | burst: program | burst: router T15 | burst: router T50 |
|---|---|---|---|---|---|---|
| write 1 | −0.033 | −0.002 | −0.084 | +0.052 | +0.029 | −0.088 |
| write 2 | +0.033 | +0.008 | −0.065 | **+0.108** | +0.037 | −0.076 |
| write 3 | **+0.147** [+0.107, +0.190] | −0.011 | −0.064 | +0.068 | +0.001 | −0.076 |

- **Rewriting the program beats writing a router** in 5 of 6 pairs, and by more (best program +0.15 and +0.11, best
  router +0.04). Routers are safer (their spread is 0.02, the programs' 0.18), because the program they route stays
  the same.
- The spread between writes is as large as any effect we measure: one writer call is not a result.
- **On new rooms 50-99 (Dec 3) the programs keep their order**: fire writes 1/2/3 0.604 / 0.737 / **0.868** (the
  fire program alone 0.698, the fair oracle 0.852), burst 0.755 / 0.782 / 0.737 (fire program alone 0.693). Fire
  write 3 is not a lucky set of rooms: on both halves it is above the planner it learned from (+0.17
  [+0.13, +0.22] over the old program on rooms 50-99). Writes 4 and 5 are running (`repeat_writes.sh`).

### Other rooms (`other_rooms.sh`, items 4/12/16, doorway moved left, two doorways; rooms 0-49)

Each task's program (trained with 8 items, one doorway in the middle), mean score and lead over the reflex:

| task | 4 items | 8 (trained) | 12 | 16 | doorway left | two doorways |
|---|---|---|---|---|---|---|
| fire | 0.826 (+0.112) | 0.698 (+0.100) | 0.596 (+0.097) | 0.508 (+0.056) | 0.673 (+0.093) | 0.715 (+0.051) |
| alarm | 0.676 (+0.019) | 0.609 (+0.083) | 0.579 (+0.095) | 0.523 (+0.108) | 0.597 (+0.075) | |
| glass | 0.752 (+0.342) | 0.733 (+0.275) | 0.698 (+0.238) | 0.625 (+0.225) | 0.666 (+0.210) | |
| wind | 0.697 (+0.131) | 0.656 (+0.151) | 0.576 (+0.146) | 0.519 (+0.159) | 0.632 (+0.163) | 0.660 (+0.155) |
| flood | 0.889 (+0.210) | 0.784 (+0.196) | 0.706 (+0.247) | 0.632 (+0.249) | 0.782 (+0.277) | 0.798 (+0.231) |
| people | 0.597 (+0.084) | 0.580 (+0.141) | 0.538 (+0.150) | 0.506 (+0.179) | 0.579 (+0.119) | 0.633 (+0.085) |
| extinguisher | 0.821 (+0.108) | 0.724 (+0.126) | 0.656 (+0.157) | 0.561 (+0.108) | 0.725 (+0.145) | 0.785 (+0.122) |
| combo | 0.555 (+0.332) | 0.503 (+0.178) | 0.506 (+0.154) | 0.463 (+0.132) | 0.486 (+0.163) | |
| burst | 0.917 (+0.203) | 0.835 (+0.233) | 0.751 (+0.266) | 0.692 (+0.253) | 0.834 (+0.271) | 0.868 (+0.215) |

(Two doorways is not played on the tasks whose hazard is the one doorway.)

- **The programs do not overfit their rooms.** Their lead over the reflex stays within noise of the trained rooms
  in 39 of 42 conditions (paired, same rooms). Scores move with the number of items for every agent alike.
- The three exceptions: combo with 4 items (lead +0.15 larger), people with 4 items (−0.06), and flood with the
  doorway moved (+0.08 larger).

### Keep learning, after the fixes, and on lockdown (rooms 0-99)

| stream | round 0 | round 1 | round 2 | round 3 |
|---|---|---|---|---|
| fire → burst, on burst | 0.688 | 0.745 | 0.761 | **0.760** |
| fire → burst, on fire | 0.698 | 0.747 | 0.759 | **0.762** |
| glass → combo, on combo | 0.446 | 0.488 | 0.540 | **0.540** |
| glass → combo, on glass | 0.730 | 0.736 | 0.775 | **0.781** |
| fire → lockdown, on lockdown | 0.664 | (no program) | 0.555 | (no program) |
| fire → lockdown, on fire | 0.698 | | 0.561 | |

- Burst and combo: the same as before the fixes, and on combo stronger (0.446 → 0.540, now above the program taught
  on combo, 0.517). Neither forgets its old task.
- **Lockdown: the critic fails.** Rounds 1 and 3 hit the writer's 40,000-token limit and gave no program; round 2's
  program is worse on both tasks (−0.11, −0.14). With an alarm that is absent in half the rooms the critic's
  verdicts disagree among themselves, and the rewrite chases them.

### What it adds up to, for the Dec 1 list

1. **Thinking time (experiment 1): settled.** A model that thinks live wins only below about 1 s a call; its real
   speed is 3-4.5 s, and measured on the real clock it loses on every task by 0.27-0.42.
2. **Program vs planner (composed):** the program taught by the planner is level with it (combo, burst slightly
   above, lockdown slightly below), at about 1 ms a decision.
3. **New hazards (experiment 3):** a program breaks only where the new hazard blocks what it does (combo); it does
   not overfit its rooms (other rooms).
4. **Router vs planning from scratch (experiment 2, route or plan):** learning a better program beats learning
   when to think, in these tasks, on every comparison; a live model as router is the worst choice. Lockdown, made
   for the router, did not change that.
5. **Keep learning (experiments 4-5):** works on burst and combo without forgetting; fails on fire → fire and on
   lockdown. One writer call per round is too noisy to say which.
6. Next: repeat the writes (5 per condition) to separate a method from a lucky write; a task where the program is
   badly wrong and thinking is cheap, for the router.

### Liane's rows in Chinmayi's "All eight at a glance" format (after both fixes)

| step | fire | alarm | glass | wind | flood | people | extinguisher | combo | burst | lockdown |
|---|---|---|---|---|---|---|---|---|---|---|
| E2 fair oracle gap (rooms 0-49, to the reflex) | +0.22 | +0.22 | +0.30 | +0.14 | +0.20 | +0.15 | +0.26 | +0.16 | +0.21 | +0.25 |
| F3 Opus, 0 s / 0.5 s a call (50 rooms) | 0.88 / 0.80 | 0.74 / 0.70 | 0.72 / 0.64 | no | no | no | no | 0.45 / 0.42 | 0.89 / 0.84 | 0.85 / 0.79 |
| F4 Opus, real time (50 rooms) | 0.41 (3.3 s) | 0.34 (3.3 s) | 0.32 (3.9 s) | no | no | no | no | 0.21 (4.5 s) | 0.45 (3.4 s) | 0.31 (3.5 s) |
| G written program, rooms 0-49 | 0.70 | 0.61 | 0.73 | 0.66 | 0.78 | 0.58 | 0.72 | 0.50 | 0.83 | 0.76 |
| H held-out rooms 50-99 | 0.70 | 0.65 | 0.73 | 0.67 | 0.80 | 0.59 | 0.75 | 0.53 | 0.85 | 0.84 |

The alarm column moves from section 12 (E2 +0.16 → +0.22) because of the door fix; people (+0.20 → +0.15) and flood
because of the walking fix. Our F3 is 0 s and 0.5 s, not Chinmayi's 0.15 s.

### Repeat writes: five writer calls for each program and router (Dec 3, `repeat_writes.sh`)

Every result above rested on one writer call. Each was repeated from the very same material: the same planner
games (programs taught by the planner, `compiled_planner/<task>_w2..w5`) or the same critic reviews (route or plan,
writes 4-5). Writer cost 36 dollars.

**The program taught by the planner's games, rooms 0-99:**

| task | write 1 (used above) | writes 2-5 | mean of 5 (sd) | fair oracle | writes below the oracle / level / above |
|---|---|---|---|---|---|
| fire | 0.698 | 0.796, 0.724, 0.755, **0.833** | 0.761 (0.054) | 0.836 | 4 / 1 / 0 |
| combo | **0.517** | 0.514, 0.459, 0.469, 0.476 | 0.487 (0.027) | 0.480 | 0 / 5 / 0 |
| burst | **0.844** | 0.754, 0.792, 0.756, 0.825 | 0.794 (0.040) | 0.826 | 3 / 2 / 0 |
| lockdown | 0.801 | **0.810**, 0.777, 0.797, 0.806 | 0.798 (0.013) | 0.821 | 1 / 4 / 0 |

(below / level / above: the paired 95% interval to the fair oracle is below 0 / includes 0 / above 0.)

- **No write is above the planner.** The best of five reaches it on every task (level); the average write is
  0.03-0.08 below it. "The program beats the planner it learned from" (section 12, combo and burst) was a lucky write
  on burst; on combo all five are level, so there it holds as "as good as".
- The fire program used everywhere above as "the program" (0.698) is the **worst** of its five writes. Against the
  best (0.833), Opus at 0 s (0.877) would be only a little above it, and the crossover in experiment 1 moves below
  0.5 s a call.
- The writes differ by up to 0.14 on the same games (fire). One writer call is a draw from a wide distribution; a
  method is its mean and spread, not one draw.

**Route or plan, five writes from the same reviews** (gap to the fire program alone; programs also on new rooms
50-99):

| | fire: program, 0-49 / 50-99 | fire: router T15 | fire: router T50 | burst: program, 0-49 / 50-99 | burst: router T15 | burst: router T50 |
|---|---|---|---|---|---|---|
| write 1 | −0.033 / −0.095 | −0.002 | −0.084 | +0.052 / +0.062 | +0.029 | −0.088 |
| write 2 | +0.033 / +0.038 | +0.008 | −0.065 | +0.108 / +0.090 | +0.037 | −0.076 |
| write 3 | +0.147 / +0.169 | −0.011 | −0.064 | +0.068 / +0.044 | +0.001 | −0.076 |
| write 4 | +0.088 / +0.066 | +0.029 | −0.087 | +0.002 / −0.023 | +0.039 | −0.076 |
| write 5 | −0.035 / −0.094 | +0.016 | −0.080 | +0.111 / +0.085 | +0.035 | −0.076 |
| **mean (sd)** | **+0.040 (0.079)** / +0.017 | +0.008 (0.016) | −0.076 (0.011) | **+0.068 (0.045)** / +0.052 | +0.028 (0.016) | −0.078 (0.005) |

- **On average, rewriting the program still beats writing a router** (fire +0.040 against +0.008, burst +0.068
  against +0.028 at T15); per write the program wins 7 of 10.
- **But the rewrite is a gamble and the router is not.** Program writes range from −0.095 to +0.169 on new rooms;
  two of the five fire rewrites make the program clearly worse. Router writes stay within ±0.04 of the program at T15
  and all lose about 0.08 at T50 (on burst, writes 2-5 are different code that thinks once per room at the same
  decision, so they play identically).
- So Tom's question has a two-part answer here: learning *what to do* has the higher mean and the higher risk;
  learning *when to think* is safe and small. With five writes and a check on held-out rooms, picking the best
  rewrite (+0.15 fire, +0.09 burst on new rooms) beats any router.

## 14. Plan (Dec 18): a program or instructions? (for the paper; not run yet)

### Why

The closest published work, "The World Won't Wait" (Pan et al., arXiv 2610.20665, Oct 2026), also prepares ahead:
a slow teacher studies games and writes **natural-language instructions** for a fast student model, which then plays
live. Ours writes a **program** that calls no model during the episode. A reviewer will ask: is the program better than
instructions written from the same material? This experiment answers it on our clock. If the program wins, it is the
paper's clearest difference from Pan et al.; if instructions to a fast model win, that is a finding too.

### What stays the same as the programs (so the comparison is fair)

- The material: the planner's games on training rooms 100-109 (`results/tasks/planner_games/<task>`), rendered by
  `compile.render_game`, the same 25 decisions a game.
- The writer: Opus 5.5, same effort and token limit, 2 rounds. Round 2 sees round 1's validation scores per room, as
  `compile.py` does.
- Validation rooms 110-119 choose the round and the best of 5 writes; test rooms 0-49 (rooms 50-99 for the chosen
  write only).
- Tasks: fire, combo, burst, lockdown (the four with 5 program writes already, section 13).

### What changes

- **Writer prompt** (`compile.build_prompt`, new `--output instructions`): the last section asks for a playbook of at
  most 400 words: rules a model choosing one option per call should follow, in a ```text block. No API doc or example
  program (the reader never calls the API); the room text as the live model sees it is kept.
- **Player** (`model_agents.model_every_command`): the playbook is appended to `ASK` ("...\n\nRules from an expert:\n"
  + playbook). Nothing else changes: same text, same menu, same clock.

### Conditions (score on rooms 0-49, paired gaps, bootstrap 95%)

| player | instructions | seconds charged per call |
|---|---|---|
| program, best of 5 on validation (section 13) | (is the program) | 0 (about 1 ms) |
| Opus 5.5 | none (section 13, have) | 0, 0.5, 1.5, 3, real clock |
| Opus 5.5 | best of 5 playbooks | 0, 0.5, 1.5, 3, real clock |
| Haiku 5.5 (the fast student) | none | 0, 0.5, real clock |
| Haiku 5.5 | best of 5 playbooks | 0, 0.5, real clock |

Opus at 0 s with a playbook is the upper bound of "instructions": if it does not beat the program even with free
thinking, instructions cannot win once time costs. Haiku on the real clock is Pan et al.'s setting (a fast student).

### Questions it answers

1. Do instructions help a live model at all here (Opus/Haiku, with vs. without, same seconds)?
2. Program vs. best instructions, at each seconds-per-call and on the real clock: where is the crossover now?
3. Are playbooks as variable across writes as programs (sd over 5 writes)?

### Cost and time (estimate)

Writer: 4 tasks x 5 writes x 2 rounds, about 25 dollars. Validation: 4 x 5 x 2 rounds x 10 rooms of Opus at 0 s,
about 50 dollars (Haiku validation is cheap). Test: Opus 4 tasks x 5 settings x 50 rooms about 150-250 dollars (the
section 12-13 rate was about 0.13 dollars a room), Haiku under 10. In all about 250-350 dollars, 2-3 days on
della-tridao through Terry's gateway.

### Not in this plan

A Pan-style teacher that plays paused games itself between rounds (TORSI). Our round 2 already rewrites from
validation outcomes; a closer replica can come later if a reviewer asks.

## 15. Plan (Dec 18): surprises or novelty? (`scripts/novelty_map.sh`; running)

Hypothesis (paper, Discussion): a hidden event does not make live thinking pay, because the response to it can be
prepared; a new problem does. Sections 12-13 support the first half (lockdown, burst, alarm: the program matches the
planner, gates gain little). For the second half, rooms 0-49:

- **A. Program matrix.** Each task's chosen program (best validation round of its best write) plays all ten tasks.
  Novelty of task B for program A = B's own program minus A's program, on B.
- **B. The planner live.** It chooses every command while the robot stands T = 5, 15, 50 ticks (0.5, 1.5, 5 s), all ten
  tasks, each with its own base rules. No model.
- **C. Opus live** on wind, flood, people, extinguisher at 0, 0.5, 1.5, 3 s a call and on the real clock (the other six
  tasks are section 13's). About 1,000 rooms, roughly 130-200 dollars.

The map: for each pair (A, B) and each seconds-per-call, does a live thinker (Opus or the planner) beat program A on
B? The hypothesis predicts it does only where novelty is high and thinking is fast.

## 16. The lock tasks (Dec 18; `tasks/fire/lock.py`, `scripts/lock_experiment.sh`; running)

Made to test the second half of section 15's hypothesis with a knob instead of an accident (glass). The doorway is
shut from the start; items beyond the partition (about half the value on average, rooms 0-99) need a one-digit
code entered at a keypad next to the doorway. The keypad shows a number 0-9; the code is the last digit of that
number plus what a rule in words gives (computed from the room at reset: item cells and values, the fire's start,
the robot's start, the partition's row). Two attempts; a wrong digit blocks the keypad 40 ticks (4 s). Codes are
spread evenly over the ten digits, so a guess opens the door in about one room in five.

Twelve rule kinds: six TRAIN (counts and sums by value, the far side's total, items in columns 0-7, the fire's
column), six NOVEL (the item nearest the fire, items within 4 steps of the robot's start, row plus column of the most
valuable item, distinct values, near-minus-far count, sum of the columns of valuable items). The novel kinds use
words the training rules never show. Training rooms 100-119 draw TRAIN only. Test rooms draw NOVEL with chance 0,
0.25, 0.5, 1 (`lock`, `lock_n25`, `lock_n50`, `lock_n100`); fire and items are the same room for room.

The planner replays the true room, so it knows every code: it is the teacher with a solver for the training kinds
(its games are on training rooms only). Room 100: it enters the right code first and scores 0.733 (the reflex 0.20);
about 3 minutes a room at K=4.

Prediction: the program learned from the planner opens the door when the rule is a TRAIN kind and mostly fails on
NOVEL ones; live Opus reads both. So the program's score falls with the novel share, Opus's does not, and the
crossover in seconds per call should rise with it.

API version 4 (`PROGRAM_API.md` section 9): `obs["lock"]`, command `("code", d)`. 266 tests pass (6 new in
`tasks/fire/tests/test_lock.py`; `test_more_tasks.py` now expects version 4).

## 17. Gates under novelty (Dec 18; `scripts/gates_novelty.sh`; running)

Sections 12-13 tried gates only where the program was prepared for the task, so the planner had little to add.
Here the same gates (never, new, oracle, always; 0.5, 1.5, 5 s per call; rooms 0-49) run over fire's program on
glass and combo (new to it: section 15's matrix, losses 0.26 and 0.12) and, as the control, over each task's own
program. No model.

**Change to `router.py` (Dec 18):** a program that gives up (returns None) now hands the decision to the planner
under every gate but "never"; before, the episode ended there with whatever was in the bag. Programs give up often
on tasks new to them. `FIRELAB_GIVE_UP_THINKS=0` restores the old rule (the existing tests use it). Sections 12-13
were played under the old rule. Section 15's planner-live runs (part B) were mid-run at the change: the 394 rooms
finished before it (`logs/novelty_planner_done_before_give_up.txt`, time in `logs/router_give_up_deployed_at`) are
to be played again under the new rule once part B ends.

First room: fire's program on glass, room 0, gate "new" at 1.5 s: 0.813 (the program alone 0.578).
