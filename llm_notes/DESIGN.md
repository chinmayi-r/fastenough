# DESIGN: the fire task on the lab simulator, chunk by chunk

One section per chunk of PLAN.md. Each says what the code does, where it lives and why there, and what the alternatives were. Written as the chunks land, Nov 22, 2026 onward.

## Chunk 0: environments on disk (no task code)

**What it does.** Puts kinder's lab-room env on the laptop in a form that can be stepped and tested, measures how fast it is, and records two defects met on the way. Files: `scripts/kinder_step_rate.py` (make, reset, 200 random steps, 200 zero steps, one render, all timed), `scripts/kinder_probe_hang.py` (timestamped construction stages with a switch that disables kinder's stdout redirect), `logs/install_kinder.log`, `logs/kinder_*.log`, NOTES.md Nov 22, ASSUMPTIONS.md A62 to A64.

**Where it lives and why.** The venv is `venv_kinder/` beside the HAZARD `venv/`, not inside it: HAZARD's venv is Python 3.10.11 with torch and mmcv pinned to it, prpl-tidybot wants 3.10.14 or newer, and the two stacks never need to import each other. The measurement scripts sit in `scripts/` with the HAZARD-era scripts because they are tooling about the simulator, not part of the task package `firelab/` that Liane will install.

**Decisions and alternatives.**
- *uv-managed interpreter versus conda or the NuGet Python we used for HAZARD.* uv was already on the machine, fetches a 3.10.20 build onto G in one command, and is what kindergarden's README recommends. conda would have added a second package manager; the NuGet route gave 3.10.11, below prpl-tidybot's floor.
- *kinematic3d backend only versus `pip install -e ".[develop]"`.* The full install pulls MuJoCo, pygame, pymunk, OpenCV and the linters, none of which the PrplLab3D env needs, and the laptop's C drive has 1 GB free, so every cache is on G and the install is kept small. Cost: the lab's requirements file for this subset is incomplete (A64) and we found out the hard way; benefit: a 57-package venv that installs in 100 s and a precise list of what the fire env depends on.
- *A monkeypatch shim for the Windows hang versus editing the kindergarden clone versus a fork.* The clone is pinned to the commit prpl-tidybot depends on and must stay byte-identical so Liane and we run the same simulator. A fork would carry a one-line change for one platform. The shim (replace `prpl3d._suppress_urdf_warnings` with `contextlib.nullcontext` on win32 before the env is built) is five lines, lives in our package, and does nothing on Linux. Cost: 115 harmless URDF warning pairs print on Windows.
- *Measuring the step rate versus taking "fast to render" on trust.* Liane said it was fast; the number decides the plan. 127 to 183 steps per second means a 500-tick episode simulates in about 3 s without rendering, and one render costs 0.86 s, so videos must be strided, as prpl-tidybot already does. These are the figures the clock's tick length and the Della budget rest on.

## Chunk 1: the fire grid, no simulator (firelab/fire.py)

**What it does.** A 16 x 15 array of int8 cell states over the lab floor, one method per verb the env will need: `cell_of` and `center_of` convert between metres and cell indices; `block_box` marks the floor under furniture; `reset` clears the fire and ignites one cell (a given one or a uniform draw over burnable cells, from the grid's own RNG so the env can hand it gymnasium's seeded generator); `step` applies the spread rule once and returns how many cells caught; `is_burning`, `coverage`, `burning_cells`, `features` are the queries the env, the agents and the stop rule read. `measure_spread.py` runs the grid alone over seeds and probabilities and prints the time-to-half-the-room table that fixed p (A57 addendum). `test_fire.py` holds ten tests, each pinning one rule.

**Where it lives and why.** `firelab/fire.py` is the first file of the package Liane will install, and it imports only numpy. Keeping the fire out of the env class means the spread rule can be tested in half a second with no pybullet, measured over hundreds of seeds in seconds, swapped for HAZARD's rule later without touching the env, and reused for a flood (a different rule, a different drain, the same grid). The env (chunk 2) owns a FireGrid and asks it questions; it never reaches into the array.

**Decisions and alternatives.**
- *Vectorised neighbour count versus a loop over burning cells.* The rule "each burning cell ignites each NORMAL neighbour with probability p" is equivalent to "a NORMAL cell with k burning neighbours ignites with probability 1 - (1 - p)^k". The second form is four shifted additions and one array of uniforms per tick, the same work whether 1 or 200 cells burn, and it draws exactly one random number per cell per tick, which makes two grids with the same seed agree for ever. The loop form would have been easier to read but 100 times slower on a full room and its random stream would depend on iteration order.
- *New fire spreads from the next tick.* `step` computes the neighbour count from the state before any ignition in that tick, so a fire front advances one cell per tick at most. HAZARD has the same property through its candidate list (fire.py:154-155, 173-181: a candidate becomes a fire only after the simulator confirms the spot on the next frame). The test with a corner ignition (2 then 3 new cells) pins it.
- *No burnout at level 1.* HAZARD's floor fires never go out (object.py:53-59). An object that burns out is a property of objects, not cells, and belongs to the valuables in chunk 3. `BURNT` exists in the enum so the extinguisher (chunk 8) has somewhere to go without changing the feature encoding.
- *One cell state integer, not a per-cell temperature.* HAZARD's objects carry a temperature that diffuses with 1/d^2 weights (object.py:84-113). That gives a smooth front and per-object ignition thresholds, but it costs an O(n^2) pass every 5 frames and nobody has ever read a temperature from an agent's observation; the agents read "is this cell on fire". A state integer is what the agent sees, so it is what the model keeps.
- *Grid geometry from tidybot's floor bounds and HAZARD's cell size.* The bounds are the box prpl-tidybot's plan preview refuses to leave (conf/config.yaml preview.floor_bounds), so an agent that stays on our grid is one the real robot could follow; 0.2 m is HAZARD's spread step (fire_utils.py:21), so one of our cells is one HAZARD fire box.
- *p chosen by measurement.* The call said 0.1; the table says that burns half the room in 5 s. 0.015 gives 31 s on the open floor, inside the 50 s episode, so the 50 % stop rule binds in most seeds and the robot has time to act but not to dawdle. Furniture will shrink the burnable set and the number is re-measured in chunk 2.
- *Line budget.* 308 raw lines, 205 lines of code once blanks, comments and docstrings are removed (counted with an ast pass). The docstrings are long on purpose: this is the file Liane reads first.

## Chunk 2: the level 1 env (firelab/types.py, firelab/env.py, firelab/__init__.py)

**What it does.** Wraps kinder's lab room so that every `step` is a tick: the parent moves the robot (and reverts it on a collision), the FireGrid spreads once, the robot's base cell is checked, health is charged, counters advance, and a new observation is built that contains kinder's robot and lab features plus one FireCell object per grid cell and one status object. `FireLab3DEnv` is the gymnasium face: a 750-float vector over a fixed object list. `firelab/__init__.py` registers `firelab/FireLab3D-l1-v0` and applies the Windows shim before any env can be built. Seven tests cover the vector shape, the furniture blocking, seeding, spread, health drain, state restore, and the two end conditions.

**Where it lives and why.**
- *`types.py` separate from `env.py`.* The type table is what agents, Liane's program API and the trace converter import to read a state; none of them should import pybullet to do it.
- *Two env classes, as kinder does it.* kinder's own envs come as an inner object-centric env and a `ConstantObjectKinDEREnv` wrapper that fixes the object list and vectorises; prpl-tidybot's `KinderSimEnv` reaches the inner one through `env.unwrapped._object_centric_env` (sim_env.py:97-99) and calls `set_state` on it. Keeping their shape means their pipeline, their recorder and their shadow sim work on our env without a special case.
- *A copy of kinder's type table, not an edit.* `Kinematic3DEnvTypeFeatures` is a module-level dict kinder's other envs read; adding our types to it would change every kinder env's observation space in the same process. `dict(...)` plus two entries costs nothing and leaves kinder untouched.

**Decisions and alternatives.**
- *Fire cells as 240 small objects versus one object with 240 features versus an `info` array.* 240 objects keeps each feature list short and lets any state reader ask "the cells whose state is BURNING" with kinder's own `get_objects`, which is how `burning_cells()` is written; one object would need positional decoding and would break `create_markdown_description`'s one-row-per-feature table into 720 rows; an `info` array is invisible to everything that reads the state vector (the program API, the recorder, Liane's compiler). Cost: a 750-dimensional vector where PrplLab3D had 38. kinder vectorises in numpy, and the step rate did not visibly move.
- *Blocking by link AABB with a z cut, versus the collision mesh, versus a hand-drawn list.* The probe showed every floor-standing link has its box bottom below 0.3 m and every wall cabinet above 1.2 m, so one threshold separates them, and the URDF has no floor or wall link that would block the whole room (a half-room-area guard is kept against a future URDF). AABBs over-block at furniture edges (A58): a robot could stand on a cell we call blocked. The mesh would be exact but costs a point-in-mesh test per cell per link; a hand list would rot when the lab file changes.
- *Health charged from the base position, not the robot's footprint.* One lookup per tick, and it matches how the agents will reason (one cell under the robot). A footprint test would make the 0.5 m-wide base touch fire half a cell earlier; worth revisiting when the three conditions are checked.
- *`goal_reached` is False.* kinder's `step` ends an episode when the parent's goal holds (cubes on the counter, prpl3d.py:262-273), which is not our task. Level 1 ends by health or the tick cap; level 2 adds its own rule in chunk 3. Overriding the hook is cheaper than reimplementing the parent's step.
- *Seeding through gymnasium's generator.* `_reset_objects` hands `self.np_random` to the grid, so `reset(seed=k)` fixes the ignition cell and every spread draw along with kinder's cube placement. Liane's train, validation and test splits (chunk 5) are then lists of integers.
- *The parent `step`'s observation is thrown away.* Calling `super().step` keeps kinder's collision-revert and grasp logic intact at the price of one extra `_get_obs` per tick. Copying the parent's 150-line step to save that call would make us maintain kinder's physics rules; not worth it at 180 steps per second.
- *`max_action_mag` as the speed cap.* kinder uses one number to clip the base deltas (metres) and the joint deltas (radians) (base_env.py:523-540). Setting it to 0.05 gives the 0.5 m/s base speed of A57 and, as a side effect, a slow arm; irrelevant while picks are magic (A60), to be split into two caps if real grasps arrive.
- *Line budget.* 370 raw, 251 code lines by the same ast count as chunk 1; one over the 250 on the code count, well over if docstrings count. If the budget is raw lines, the tests (115) would move to a chunk of their own next time.

## Chunk 3a: the gate check (Nov 22)

**What it does.** `firelab/gate.py` answers one question about a set of task rules before they are built in kinder: with the clock off, do random, the reflex and an agent with unlimited time separate (PLAN.md 0a, A65)? It models the task on the bare fire grid: the robot is a cell, a step to a neighbouring cell costs 4 ticks, a pick 10, a drop 5; items sit in cells, lose 2 % of their value per tick once their cell burns, and count as saved when dropped in the safe strip; health drops per tick in a burning cell; the episode ends at 50 % coverage, 500 ticks or health 0. Three agents play the same worlds: `random_agent` (uniform over go-to-item, go-home, pick, drop, wait), `reflex` (most valuable item first, never enters fire, one item at a time) and `planner` (tries every order of rescues and every cross-the-fire choice, knowing the future of the fire). `main` prints, per rule set, the three mean scores over 25 seeds, the planner-minus-reflex gap with a paired bootstrap interval, and a verdict against the A65 thresholds.

**Where it lives.** `firelab/gate.py` (288 lines, 218 of code), `firelab/test_gate.py` (65, 41 of code), both pure Python on top of `firelab/fire.py`; no kinder import of its own. Log: `logs/gate_nov22.log`.

**Why this way, against the alternatives.**
- *The fire is computed once per world, not stepped during play.* The fire never depends on the robot, so `make_world` runs FireGrid to the end and stores the tick at which each cell ignites. Every question an agent asks (is this cell burning at tick t, what is this item worth at tick t) is then arithmetic, and the planner can try thousands of rescue orders in seconds. Alternative: step a FireGrid inside every trial, which is the same answer about 100 times slower. This stops being valid the day an agent can change the fire (extinguisher, fire door); then the search has to carry the fire state.
- *The planner knows the future.* That makes it an upper bound, not a stand-in for an LLM or a human: if even it cannot beat the reflex by the margin, nothing can, and the rules are rejected without spending a token. If it passes, condition 2 still has to be shown with a strong LLM and CR playing. Alternative: a planner that samples possible fires, which is the more honest proxy and the next thing to add if a rule set passes the bound.
- *The reflex is kept as it was in HAZARD and RRARA* (most valuable first; CR, Nov 22), plus "never step into fire" and re-routing after every cell. It is not tuned per rule set and not replaced by a best-of-several-rules family.
- *Random has no "done" command.* Including it would end most random episodes at once and make condition 1 trivially true.
- *The grid model is cruder than the kinder env will be*: 4-neighbour moves, pick only from the item cell (not within 0.5 m), no arm. It is for rejecting rule sets, not for reporting scores (A66).

**What it found.** No rule set made of the existing knobs passes with room to spare; see NOTES.md Nov 22 and the A65 addendum.

**The reflex on the real robot (CR asked, Nov 22).** Read from prpl-tidybot, not measured: the real pipeline is ceiling cameras and ArUco markers into a marker-detector server (`src/prpl_tidybot/marker_detector/`, README "Launching the servers"), a perceiver that turns detections into the same object-centric state the sim gives (`real_sim/perceivers/kinematic3d.py`), and a 10 Hz control loop (`third_party/constants.py:48-49`). The real arm and camera interfaces for the lab env still raise NotImplementedError (README, the `prpl3d-o1 mode=real` example). So the same reflex rule can run there unchanged, because it needs only the object list, a value table keyed by object id and the skills. What changes around it: a safety layer first (stop or back off inside a margin of the hazard or an obstacle, every control period, whatever the planner is doing: Tom's "keep it alive while it compiles", Nov 17); margins instead of "not in a burning cell" (pose noise, stopping distance); skills that take seconds and sometimes fail, so the rule needs a retry-or-abandon clause; and a fire that is virtual, an overlay in the state, since nothing burns in the lab.

## Chunk 3b: bag and exit, the two planners, and the grid (Nov 22)

**What changed.** `firelab/gate.py` gained five knobs on `Task` (values, pick_ticks, drain, end_coverage, bag), a bag (any number of items, banked when the robot drops in the safe strip alive and in time; with the bag off the old one-item-per-trip rule), one search `plan()` used by two planners, a `forecast()`, a diagnostic reflex, and `evaluate()`. `firelab/gate_grid.py` runs every combination of the knobs and writes one CSV row per rule set. `scripts/gate_exit_rules.py` is a diagnostic on the reflex exit rule.

**Where it lives.** `firelab/gate.py` (343 lines, 254 of code), `firelab/gate_grid.py` (106, 87), `firelab/test_gate.py` (101, 67), `scripts/gate_exit_rules.py` (72). Results in `firelab/results/firelab_gate/grid.csv`.

**Why this way, against the alternatives.**
- *One fire per seed for every rule set.* `fire_history` is cached on (seed, walls, p, cap) and items come from their own random stream, so two rule sets differ only in the rules, and gaps are paired by seed. Alternative: a fresh world per rule set, which adds fire-to-fire noise to every comparison.
- *Two planners from one search.* `planner_all` runs `plan()` on the true future; `planner_now` runs the same `plan()` on a forecast built from the fire as it is now, does only the first action, and replans. The forecast is the simplest that uses the rules: each cell ignites 30 ticks per cell of distance from the burning cells (the measured median front speed). Alternative: sampling many possible fires and planning against the average, which is closer to what a careful agent would do and many times the cost; worth it only for finalists.
- *Pruning by dominance instead of a different algorithm.* With a bag the orders of 8 items are 8! before choices of when to go home. `plan()` keeps, per (items taken, place, load count), the visits seen so far and drops a new visit that is no better in time, health, load value and banked value. It stays exact because fire only grows and values only fall, so arriving earlier with more is never worse. Alternative: a forward dynamic programme over subsets, the same idea with more code; or Della, not needed (the whole grid is about 32 CPU-minutes).
- *The diagnostics are not agents of record.* The value-per-tick reflex and the alternative exit rules exist to test whether a gap is a property of the task or of one weak rule.

**What it found.** NOTES.md Nov 22 (late), A65 addendum 2, A68 addendum: the bag is what opens a gap; most of the largest gaps are the reflex exit rule; the candidate that survives is 8 items, bag, fast picks.

## Chunk 3c: buildable layouts, robot width, exit rules and the clock (Nov 22)

**What changed.** `firelab/gate.py`: the `walls` switch became `layout` (four layouts in `LAYOUTS`) plus `clearance`; `World.open` holds the cells the robot may stand in and `route` uses it; `reflex` takes its exit rule as arguments and `EXIT_RULES` names four of them, with "bank after every pick" as the official one; `planner_now` takes a `charge` in ticks per decision; `unreachable` counts items no route can reach; `evaluate` returns every agent's score for every seed. New `firelab/gate_clock.py` runs layout variants x rule sets x seeds in chunks of 10 seeds and writes one CSV row per room.

**Where it lives.** `firelab/gate.py` (388 lines, 287 of code), `firelab/gate_clock.py` (115, 96), `firelab/test_gate.py` (125, 84). Results: `firelab/results/firelab_gate/clock_seeds_fast.csv`, `clock_seeds_slow.csv`.

**Why this way, against the alternatives.**
- *Robot width as a set of enterable cells, not a wider robot.* The base is 0.51 m x 0.55 m, so its centre cannot come within about a cell of an obstacle. Removing every free cell that touches a wall or furniture cell from `World.open` gives that with one set and no change to the search. The fire keeps using the real walls (`World.burn`). Alternative: a robot occupying 3 x 3 cells, which needs footprint checks in every move and in the health rule.
- *The clock as ticks spent standing before each action.* It is RRARA's rule (decision time becomes world time with the body still) with the cost as a knob instead of a measured wall time, so one planner can be run at several costs. The planner knows its cost and plans from where it will be when the thinking ends; otherwise it would be handicapped twice, by the wait and by a stale plan. Alternative not built: thinking once for several actions, or thinking while moving, which is Tom's fast-and-slow idea and the next thing to test in this model if we stay in it.
- *One row per room.* The report is recomputed from the per-room CSV, so a new column or a different grouping needs no rerun, and single rooms can be inspected.

**What it found.** NOTES.md Nov 22 (23:30): the gap survives 0.8 m doorways and the robot-width rule (+0.12 to +0.23); the planner loses to the reflex somewhere between 0.2 s and 2 s per decision; slowing the fire makes 2 s decisions pay only by shrinking the gap.

## Chunk 3d: reach, plan-and-commit, think-while-moving (Nov 23)

**What changed.** In `firelab/gate.py`: a `reach` knob and `within_reach`, so an item can be picked from a neighbouring cell; `walk` and `act` take an `until` tick; the reflex loop moved into `run_reflex`, which can start from any state and stop at a tick; `plan` returns the whole list of actions; `stand`, `reflex_until` and `thinker` replace the body of `planner_now`. New `firelab/gate_agents.py` runs the three thinking agents at six costs on the chosen layout and writes one row per room.

**Where it lives.** `firelab/gate.py` (changed functions only, about 60 new lines), `firelab/gate_agents.py` (new, 96 lines), `firelab/test_gate.py` (3 new tests, 35 lines). Results: `firelab/results/firelab_gate/agents_seeds.csv`.

**Why this way, against the alternatives.**
- *One loop for three agents.* `thinker` has two switches. `commit` decides how much of the plan is carried out before the next thought (one action or all of it). `moving` decides what the body does during a thought (`stand` or `reflex_until`). The same body function is run twice per thought: once on the forecast, to predict where the robot will be when the thought ends, and once on the real world. Alternative: three separate functions, which would repeat the forecast-plan-act loop three times and let the agents drift apart in small ways.
- *The reflex during a thought is the official reflex, unchanged.* `run_reflex` is the old loop with a stop tick, so agent B's body does exactly what the reflex agent would do. Alternative: a simpler stand-in such as "walk toward the safe strip", which would make B's result depend on a second, invented rule.
- *"Blocked" means an action cannot be carried out.* A committed plan is a list of actions; walking re-routes around new fire without a thought, as the reflex's walking does, and a thought is spent only when no fire-free route is left, the item is gone, or the plan has run out. Alternative: storing the planned path cell by cell and re-thinking when the next planned cell burns, which is closer to CR's wording ("when the next step would enter fire") and thinks more often; noted as A70.
- *Reach as a goal test.* `within_reach(w, k)` returns the test "is this cell close enough to item k", and walking, picking, the diagnostic reflex and the unreachable count all use it. Alternative CR offered: never place items next to walls, which changes where items can be and hides the constraint the real robot has.

**What it found.** NOTES.md Nov 23: unreachable items are 0; always-deliberate loses at 2 s per thought; plan-and-commit still wins at 2 s; think-while-moving still wins at 10 s on means. All four rule sets have been run (6-item at 00:35 on battery, 8-item at 02:05 on mains); the pattern is the same in all four.

## Chunk 3e: the level-2 room in kinder (Nov 23)

**What it is.** The room the rule check settled on, built in the simulator: one partition across the room at y = -0.4 with one 0.8 m doorway, the base stopped by partition, furniture and the edge of the floor, a safe strip (y >= 0.7), and a fire that starts and spreads exactly as in room `seed` of the rule check. No items, bag or score yet (chunk 3f); the `l2` gymnasium id is registered there, when the task is whole.

**Where it lives.** `firelab/env.py` (62 new lines): three settings on `FireLabConfig`, the constants `ONE_DOORWAY` and `LEVEL2`, and seven small methods on `ObjectCentricFireLab3DEnv`. `firelab/test_room.py` (93 lines, 9 tests). `scripts/kinder_probe_base_collisions.py` (40 lines, the measurement behind the fence). `scripts/firelab_room.py` (42 lines, the picture `firelab/results/firelab_show/level2_room.png`).

**Why this way, against the alternatives.**
- *The partition is a list of boxes in the config, and each box does two jobs.* `_build_partitions` turns a box into a pybullet body (what the base hits) and into BLOCKED cells (what the fire cannot enter). One list, so the wall the robot meets and the wall the fire meets cannot drift apart. Alternative: a second URDF for the room, which is more to maintain and gives the fire grid nothing.
- *A fence, not outer walls.* The probe showed the kinder room has no outer walls: the base drove 4 m off the floor. `_robot_or_held_object_collision_exists` now also answers "yes" when the base centre is off the grid, and kinder's own step then reverts the move (base_env.py:578-585). That is the rule check's confinement exactly. Alternative: four wall bodies, which need invented positions and would stop the 0.51 m base from centring on edge cells that the rule check let it use.
- *Base collisions on at every level.* One line in `__init__` (`check_base_collisions=True`); kinder then tests the base against the lab, the cubes and, through `_get_collision_object_ids`, the partition. Alternative: level 2 only, which leaves a level 1 where the robot drives through cabinets.
- *The seed names the room.* At level 2 the fire gets its own generator `default_rng(seed)` and picks its first cell the way `gate.fire_history` does, so a score in the simulator can be set next to the rule check's score for the same room. Alternative: gymnasium's shared generator, as at level 1; then kinder's own draws come first and no room would match.
- *The room is defined in env.py, not imported from gate.py.* The env should not depend on the planning model. A test (`test_floor_plan_is_the_rule_checks_one_doorway_room`) holds the two together instead.

**What the tests show.** Straight back from home the base is stopped by the wall (its edge is at x = 0.555, the doorway ends at 0.5); 0.2 m to the left it passes and reaches y = -1.2. The fence holds at x = -1.5. The cabinets stop it near y = 1.05. Rooms 0 to 3 have the same burning cells at tick 0 and tick 60 as the rule check.

**Open (A71 g).** With base collisions on, the base collides with cubes on the floor; in the rule check the robot could cross an item's cell. To settle before chunk 3f.

## Chunk 3f-1: the item rules, no simulator (Nov 23)

**What it is.** `firelab/items.py`: where each item is (floor, bag, saved, lost), what it is worth, and the one pick or drop the robot is in the middle of. It knows only grid cells and ticks, like `fire.py`. Chunk 3f-2 will call it once per tick from the env.

**Where it lives.** `firelab/items.py` (103 lines): `ItemRules` (the settings; the defaults are CR's main rule set) and `Items` with `place`, `burn`, `in_reach`, `start_pick`, `start_drop`, `tick`, `total`, `score`. `firelab/test_items.py` (104 lines, 19 tests).

**Why this way, against the alternatives.**
- *Our own items, not kinder's cubes.* kinder's grasp holds one object and needs the arm to touch it (base_env.py:595-621). The task has a bag and a magic pick, so none of that code fits. Alternative: subclass around kinder's `_grasped_object`, which would fight it at every step.
- *A file with no simulator.* The rules can be tested against the rule check in four seconds, with no room to build, and CR can read them without knowing pybullet. Alternative: methods on the env, as the room chunk did; fine for ten lines, not for the task's scoring.
- *A pick or drop is a job with a countdown.* `start_pick` records ("pick", k) and 10 ticks; `tick` counts down once per env step and applies the job on its last tick. One env step stays one tick (D2). Alternative: one env step that silently runs 10 ticks, as the rule check's `spend` does; simpler, but then a step would no longer mean a tick, and the clock chunk charges time in ticks.
- *Value is stored and decremented, not computed from the tick the cell caught fire.* The current value is then part of the state, so kinder's set_state (which prpl-tidybot uses to carry out a skill) restores it with nothing hidden. The tests check that the decrement gives the rule check's formula.
- *Unnamed pick = the most valuable item in reach.* The rule check took the lowest-numbered one (gate.py:215), which only mattered to its random agent. A named item is supported for the skills chunk.

**What the tests show.** For rooms 0 to 4: the same cells and values as `gate.make_world`; the same values as `gate.value` at ticks 50, 150 and 300; and for each of the 6 items, a pick begun while the item is already burning followed by a drop gives the same held value and the same score as `gate.pick` and `gate.drop`.

## Chunk 3f-2: the items in the room (Nov 23)

**What it is.** Level 2 as a whole task in the simulator: the items of `firelab/items.py` are placed in the room, shown in the state vector, picked and dropped through the gripper signal, and scored. `firelab/FireLab3D-l2-v0` is registered with the main rule set; `num_items=` and `values=` change it.

**Where it lives.** `firelab/env.py` (79 new lines: three settings, `level_config`, `_show_items`, and additions to `__init__`, `_reset_objects`, `_get_obs`, `_set_object_states`, `step`, the wrapper). `firelab/types.py` (11 lines: `ItemType`, `item_name`, three job features on the status). `firelab/__init__.py` (the id). `firelab/test_level2.py` (109 lines, 9 tests).

**Why this way, against the alternatives.**
- *Pick and drop ride on the gripper number kinder already has.* The last number of every action is the gripper: below -0.5 is "close", above 0.5 is "open" (base_env.py:588-593). "Close" starts a pick, "open" starts a drop. Every agent, including a random one, can therefore do everything through the ordinary `step(action)`. Alternative: separate methods `env.pick(k)` and `env.drop()`; clearer to call, but invisible to gymnasium wrappers and to prpl-tidybot's sim pipeline.
- *The robot is frozen during a job by zeroing the action.* One line in `step`; kinder then moves nothing. Alternative: let it move and cancel the job, which adds a rule the rule check never had.
- *Each item is an object in the state with five numbers* (x, y, value, start, where), and the job is three numbers on the status object. Everything an agent needs is in the vector, and kinder's set_state restores it (tested mid-pick). Alternative: `info` only, which prpl-tidybot's skill execution by set_state would lose.
- *Each item also has a small blue box in pybullet.* It is there to be seen, and to be bumped into if `items_block_base` is switched on. With the switch off the boxes are simply left out of the list kinder checks, so the base passes over them.
- *Order inside one step:* start a job, move, fire spreads, health, then the items burn (using the cells that were on fire when the tick began, which gives the rule check's formula), then the job counts down. A drop that ends on the tick the episode ends banks nothing, as in the rule check.

**What the tests show.** Rooms 0 to 3 have the rule check's items. A pick takes exactly 10 steps and pushing during it moves nothing; a drop outside the safe strip is refused; a drop inside takes 5 steps and the reward on the fifth is the item's value. With a robot that cannot die standing still, rooms 0 and 1 end at exactly the rule check's tick.

**Not done yet.** No agent can walk to an item: that needs the skills chunk (routes around fire, walls and furniture). The first run of random and the reflex comes after it.

## Chunk 4: skills (Nov 23)

**What it is.** `firelab/skills.py`: the things a robot in the level-2 room can be told to do. `walk` to a goal, `get` item k, go `home` and bank, `wait`. Each one steps the env tick by tick and returns `Result(ticks, done, reason)`. Random, the reflex and every later agent act only through these.

**Where it lives.** `firelab/skills.py` (150 lines): `Result` and `Skills` with `cell`, `route`, `walk`, `wait`, `get`, `home` and three helpers (`_step`, `_finish`, `_drive`). `firelab/test_skills.py` (92 lines, 7 tests). `scripts/kinder_probe_clear_cells.py` (34 lines, the measurement behind the walkable cells). 276 new lines in all, 26 over the 250 limit: the probe was not in my estimate.

**Why this way, against the alternatives.**
- *The walker uses the rule check's rule for where the base may stand, after measuring it.* The probe put the base on every free cell centre and asked kinder whether it collides: 161 cells are free, exactly the 161 the rule check allowed (no cell around or under the base is a wall or furniture). So the rule is kept as one set built at start-up. Alternative: ask kinder about every candidate cell while planning, which is slow and gives the same answer.
- *Routes are the rule check's breadth-first search over cells*, with the same neighbour order, so ties are broken the same way. A route keeps out of cells burning now unless told to cross. Alternative: A* over metres with the base's real shape; more faithful to a real planner, but then a difference from the rule check could come from the route finder and not from the simulator.
- *The route is found again after every cell.* The fire moves while the robot walks; this is what the rule check's robot without foresight did.
- *Every skill reports what happened, not what was asked.* `done` is true only if the robot is at the goal, the item is in the bag, or what was carried is now saved. A move kinder reverts is reported as "blocked". This is the lesson of HAZARD's silent failures (A32).
- *`get` names its item by calling `items.start_pick(cell, k)`*; a gripper "close" through `step` would take the most valuable item in reach, which is not always the one asked for. `home` uses the ordinary gripper "open".

**What the tests show.** In a room with the fire frozen: 6 cells through the doorway take exactly 24 ticks; fire in the doorway gives "no route", and with `cross=True` the robot goes through and loses health; `get` then `home` costs 26 and 17 ticks and scores 3/25; an empty-bag `home`, a second `get` of the same item, a drive into the wall and anything after the episode's end all report failure.

## Chunk 5a: random and the reflex as agents (Nov 23)

**What it is.** `firelab/agents.py`: `reflex` and `random_agent`, copied from the rule check, written against a "body" (anything with the skills and a few look-ups). Two bodies exist: `Skills` (the robot in the simulator) and `GateSkills` (the robot on the rule check's board). The runner and the first run are chunk 5b.

**Where it lives.** `firelab/agents.py` (120 lines). `firelab/skills.py` (+49 lines: `pick` and `drop` split out of `get` and `home`; the goals `near` and `safe`; the look-ups `count`, `live`, `value`, `carrying`, `item_cell`, `score`; a counter of time spent inside `env.step`). `firelab/test_agents.py` (62 lines, 13 tests). 231 new lines.

**Why this way, against the alternatives.**
- *One agent, two worlds.* CR asked for the simulator's score beside the rule check's for every room, with the differences explained. If the reflex in the simulator were a second piece of code, a difference could be the code. With one `reflex` run on two bodies, a difference can only be the world, and the two logs show the first command where they part. Alternative: call `gate.reflex` for the rule check's number and a separate simulator reflex; simpler, but it cannot say why two scores differ.
- *`GateSkills` hands every call to the existing function in `gate.py`* and changes nothing there; the rule check stays closed. A test holds it to the originals: on rooms 0 to 9 the copies score exactly what `gate.reflex` and `gate.random_agent` score.
- *Agents look only through the body's look-ups* (`live`, `value`, `carrying`, `cell`, `item_cell`), never into the env. That is the list of things a real-robot version must provide.
- *Each agent returns a log*, one line per command: command, item, tick when it ended, Result. It is what the comparison reads, and later what the clock charges against.
- *`Skills` counts the seconds spent inside `env.step`.* A runner can subtract it from the wall time of an episode to get the agent's own thinking time (CLAUDE.md rule 5, latency from day one).

**What the tests show.** With the fire frozen, the reflex in the simulator and on the rule check's board give the same commands on the same items with the same outcomes and the same score (0.875 in room 2, 0.774 in room 5). The simulator is exactly 2 ticks ahead throughout, because its first step from home is half a cell (A74 c).

## Chunk 5b: the runner (Nov 23)

**What it is.** `firelab/run_rooms.py`: plays each room with random and the reflex in the simulator, plays the same room with the same agent on the rule check's board, and writes one CSV row per room and agent. `--report-only` reprints the table from the CSV.

**Where it lives.** `firelab/run_rooms.py` (122 lines): `AGENTS`, `parted`, `play`, `report`, `main`. `firelab/test_run_rooms.py` (34 lines, 2 tests). Output: `firelab/results/firelab_sim/first_run.csv`.

**Why this way, against the alternatives.**
- *Both worlds in one row.* The comparison CR asked for is per room, so the pair is made at the moment of the run and cannot be mismatched later. Alternative: read the rule check's old CSVs; those were made with 6 items or without the pick-from-neighbour rule, so they are not the current numbers.
- *`parted` finds the first command where the two logs differ* in command, item or outcome (ticks alone do not count: the simulator is known to run 2 ticks ahead). The row stores that command from both sides, which is the starting point for saying why a room's scores differ.
- *One room is built once and reset per episode*, in one process. At about 5 s an episode there is nothing to gain from workers for 100 episodes, and one process keeps the timing honest.
- *Thinking time is measured, not charged.* Each row has the agent's own seconds (episode wall time minus time inside `env.step`) and what that would be in ticks at 10 ticks per second. The clock chunk will charge it; this run only records it.
- *Resume by (room, agent).* A stopped run continues where it was; rows already in the CSV are not replayed.

## Chunk 6a: the planner for the simulator (Nov 23)

**What it is.** `firelab/planner.py`: `plan`, the rule check's exhaustive search with a count of its search steps, and `board_from`, which builds the rule check's board from the simulator's present state. Both bodies gain `believe()`, which returns that board: in the simulator through `board_from`, on the rule check's own board through `gate.forecast`.

**Where it lives.** `firelab/planner.py` (73 lines), `firelab/test_planner.py` (61 lines, 14 tests), 3 lines each in `firelab/skills.py` and `firelab/agents.py`. 140 new lines. Also written now, outside the chunk: `scripts/della_firelab_setup.sh` (38 lines) and `scripts/sync_to_clone.sh` (17 lines).

**Why this way, against the alternatives.**
- *The search is a copy, not an edit.* CR's decision 1: `gate.py` stays byte for byte what produced the Nov 22 to 23 numbers. The copy differs by one line (`steps += 1`); tests hold it to `gate.plan` on rooms 0 to 9 at 6 items and room 0 at 8.
- *A search step is one state expanded* (one call of `search`). It is what the declared cost will charge for. At 8 items the first plan takes 586 to 20 738 steps over rooms 0 to 5, and a step costs 0.16 to 0.35 ms on the laptop, so steps track seconds closely enough to stand in for them.
- *The board is rebuilt from the state the robot sees, not carried over from the rule check.* Burning cells come from the fire grid. How long an item has burned is not in the state, so it is read off the value the item has lost (value now against value at reset, 2 % per tick). The future fire is `gate.forecast`, unchanged. Alternative: let the planner read the simulator's true future fire; that is the all-knowing planner, which no real agent can be.
- *Checked equal, not assumed equal.* With the robot standing still in both worlds, the simulator's board and the rule check's forecast are compared at ticks 0, 60 and 120 in rooms 0 to 2: same cells burning, same forecast for every other cell, same end tick, same item values now and later, same plan and the same number of search steps.

## Chunk 6b: the clock and the three thinking agents (Nov 23)

**What it is.** `firelab/clock.py`: what a thought costs, two ways (measured seconds; declared = search steps times a fixed number of seconds), both recorded for every thought, one of them charged. `firelab/thinkers.py`: the three planning agents as one loop with two switches, a port of `gate.thinker` onto a body, and `seen`, the record of what the agent knew when a thought began.

**Where it lives.** `firelab/clock.py` (59 lines), `firelab/thinkers.py` (73), `firelab/test_thinkers.py` (76, 11 tests), a deadline tick on `walk`, `get`, `home` in `firelab/skills.py` (+8) and on `reflex` and `GateSkills` in `firelab/agents.py` (+4). 220 new lines.

**Why this way, against the alternatives.**
- *One loop for three agents*, as in the rule check: `commit` decides how much of a plan is carried out before the next thought, `moving` decides what the body does during a thought. On the rule check's board each agent scores exactly what `gate.thinker` scores at charges 0 and 20 in rooms 0 to 3 (tested), so the port adds nothing of its own.
- *The estimate* (CR's decision 2). Before a thought the agent says how many ticks it expects to think and plans from the state it predicts for that moment: standing, or the reflex run forward on its believed board. Then the true cost is charged. With the clock off or fixed the estimate is exact; otherwise it is the timing table for the first thought and the last charge afterwards. Estimate and charge are both in the record.
- *"The reflex acts while the plan is made" is done in order*: the plan is made and timed, then the world is advanced by the charged ticks with the reflex acting. The fire does not depend on the planner and the planner's input was fixed when the thought began, so this equals running them side by side, and it is repeatable. Alternative: real threads in real time, which is not repeatable.
- *A deadline on the skills, not a second reflex.* `reflex(body, until=...)` is the same reflex; `walk` stops at the cell it is on when the clock reaches the deadline, and a pick or drop that has begun is finished (A70 c).
- *The saved game is built from the believed board*, the exact input the planner had: tick, cell, health, bag, every item with value now and at reset, the burning cells, the forecast end. Alternative: the raw state vector, which is 800 numbers and not what the planner reads.

## Chunk 6c: the runner for any agent and clock (Nov 23)

**What it is.** `firelab/run_rooms.py` now plays any of random, reflex, always, commit, moving under any clock; writes each run into its own folder (`firelab/results/firelab_sim/<tag>/`), one rows file per invocation and one game file per episode; and times one fixed reference plan at the start so every result names the machine's speed. `scripts/della_firelab_rooms.slurm` runs one room per array task on one core.

**Where it lives.** `firelab/run_rooms.py` (185 lines, was 122), `firelab/test_run_rooms.py` (50, was 34), `scripts/della_firelab_rooms.slurm` (29). 108 new lines.

**Why this way, against the alternatives.**
- *A folder per run with a rows file per invocation.* Fifty Della tasks can write at once without sharing a file; the report reads every rows file in the folder. Alternative: one CSV with locking.
- *One game file per episode*, JSON lines: the episode (rule set, machine, reference plan), every thought (seen, estimate, plan, both costs, ticks charged), every command with its result, the outcome. This is what CR asked to keep for Liane's method.
- *The rule check's board stays optional* (`--no-board`). Under the clock off, fixed or declared the board run is exact and comparable; it doubles the planning time. Under the measured clock it is not comparable and should be off.

## Chunk 7a: the observation dictionary and the commands (Nov 23)

**What it is.** `firelab/interface.py`: `Session` wraps the robot in the simulator and is the only thing an outside agent touches. `observe()` gives the room as one plain dictionary; `legal()` gives the menu worth offering now; `check()` says whether a command is well-formed; `do()` carries one out through the skills and returns `Result(ticks, done, reason)`.

**Where it lives.** `firelab/interface.py` (142 lines), `firelab/test_interface.py` (73 lines, 12 tests). 215 new lines.

**Why this way, against the alternatives.**
- *A dictionary of plain numbers, strings and lists.* It survives `json.dumps` unchanged (tested), so it can be saved in a game, sent to a model, or handed to a program. It is shaped after `scripts/compiled/API.md` where that fits (`last_command`, `last_result`, the items as a list of records). Alternative: the 800-number state vector, which no program author or model can read.
- *Distances are in it.* Each item carries the cells and ticks of a fire-free route, or none; so does the safe strip. A program does not need its own route finder to be a sensible reflex. Alternative: leave routing to each agent, as HAZARD's API had to (`Paths`).
- *An illegal command costs a tick and is recorded*, as in API.md; the episode goes on. A legal command that cannot be done costs what the skill says, often nothing.
- *Fully observed.* Every item and every burning cell is in the dictionary. HAZARD gave only what the camera had seen; that is a property of this room, written at the top of the file.

## Chunk 7b: the room as text (Nov 23)

**What it is.** `firelab/text.py`: `describe(obs, options, history, note)` turns the dictionary into what a language model reads: time and the two ways the episode ends, the robot, the bag, the costs, every item with its worth, what it is losing and how far it is, the whole history with results and reasons, a character map, and lettered options. `say(command, obs)` words one command with its predicted cost.

**Where it lives.** `firelab/text.py` (89 lines), `firelab/test_text.py` (60 lines, 3 tests). 149 new lines.

**Why this way.** It is CR's honest text (A32, A41) for this room: nothing is in the text that is not in the dictionary, and every option carries its cost. The map is redundant with the item list on purpose: models read one or the other better. Alternative: the HAZARD prompt template, which hid costs and reasons.

## Chunk 7c: programs (Nov 23)

**What it is.** `firelab/programs.py`: Liane's contract. A program is a file with `class Policy` having `__init__(rules)` and `decide(obs)`; `load_program` refuses anything that imports outside a short list; `run_program` plays an episode and records every decision with the time `decide` took. `firelab/examples/reflex_program.py` is the official reflex in that shape.

**Where it lives.** `firelab/programs.py` (81 lines), the example (36), `firelab/test_programs.py` (58 lines, 2 tests). 175 new lines.

**Why this way.** It is a port of `scripts/compiled/api.py`'s loader, so Liane's compiler prompt and validator carry over with the observation swapped. The example is held to our reflex: in room 0 with the fire moving it gives the same commands with the same results at the same ticks, and the same score (tested). One difference from the first draft, found by that test: a legal command that cannot be done is free, as it is for our reflex; ten in a row cost a tick, so a program cannot loop forever.

## Chunk 8a: one way to ask a model (Nov 23)

**What it is.** `firelab/models.py`: `ask(text, options, instructions)` on a model object returns an `Answer`: the option chosen or none, the raw text, the seconds, the tokens in and out, the stop reason, and why there is no answer if there is none. `Jev` is a port of `scripts/jev/client.py`. `Claude` uses the official `anthropic` package. `Fake` answers a fixed option with no network.

**Where it lives.** `firelab/models.py` (148 lines), `firelab/test_models.py` (99 lines, 7 tests). 247 new lines.

**Why this way.**
- *The Anthropic call follows the claude-api skill's Python reference*, read on Nov 23: `client.messages.create` with `output_config={"effort": "low"}`, no thinking setting (it cannot be disabled on claude-opus-5-5), no temperature, `max_tokens` 16000 because thinking counts against it. A test checks the request carries none of thinking, temperature, forced tool choice or a fallback model.
- *The stop reason is checked before the answer is read.* A test uses a response whose content raises if touched, with stop reasons refusal and max_tokens.
- *No answer is an Answer.* A refusal, a cut-off, an API error or text with no option letter all come back as "no answer" with a reason; nothing raises into the episode and no second model is asked (CR).
- *The key is a file path.* Its first line goes to the client; it is never printed, logged or put in a game. The `anthropic` package is imported only when a Claude model is made, so the laptop and the tests do not need it.

## Chunk 8b: the agents on a model (Nov 23)

**What it is.** `firelab/model_agents.py`: `model_every_command` (ask before every command, stand while the model answers) and `rrara_v1` (PLAN.md section 7: our rule acts at once, the model checks the command in the background, an invalid answer replaces the rule's next choice). Two toggles: accounting free or strict, call time measured or declared. `agents.reflex_choice` is the rule as one decision. `run_rooms.py` runs both (`--agents model rrara1 --model ... --key-file ... --accounting ... --call-time ... --seconds-per-call ...`) and saves, per call, the text the model saw and what it answered.

**Where it lives.** `firelab/model_agents.py` (119 lines), `firelab/test_model_agents.py` (101 lines, 6 tests), `firelab/agents.py` (+10), `firelab/run_rooms.py` (+27). 257 new lines, 7 over the limit.

**Why this way.**
- *The rule is our reflex, one decision at a time.* `reflex()` now calls `reflex_choice`, so RRARA's rule and the reflex baseline cannot drift apart. With a checker that always answers valid, or never answers, `rrara_v1` plays exactly as the reflex (tested): the wiring check.
- *In order, no threads.* The call is made when the check begins and its answer is given a tick at which it exists; strict accounting compares that tick with the next decision. Same episode as running side by side, and repeatable.
- *The toggles are arguments, recorded in every call.* The same slow stand-in model overrides the rule when its time is declared as 0.2 s and never does when it is measured as 100 s under strict accounting (tested): this is the "fast model as good as a strong one" experiment CR asked for.
- *The checker's options.* Option A is "valid: keep the rule's command"; the others are the rest of the menu. An answer of A changes nothing; any other letter is "invalid, take this next".

## Liane's method on the fire task, offline first version: the writing step and the validation step (Nov 23)

**What it is.** Two steps ported from `scripts/compiled/` (the HAZARD version, A39) to the fire task, for the list CR sent through the other chat (A99). `firelab/compile.py` is the writing step: it turns saved games of a slow model into a prompt, asks Opus for a program, writes the program to a file and audits it. `firelab/validate.py` is the validation step: a program plays rooms alone, beside our reflex. `firelab/PROGRAM_API.md` is the description of what a program can see and which commands it can give; it goes into the writer's prompt. `scripts/liane_offline.sh` runs the whole loop in order on Della.

**Where it lives.** `firelab/compile.py` (160 lines), `firelab/validate.py` (95 lines), `firelab/test_compile.py` (81 lines, 5 tests), `firelab/PROGRAM_API.md` (83 lines), `scripts/liane_offline.sh` (69 lines), one price added in `firelab/models.py`. The code and tests are 336 new lines, over the 250 limit; I wrote the two steps as one chunk because the validation file is the writer's input from round 2 on. Decided without CR, to review.

**Why this way, against the alternatives.**
- *The writer sees the state lines of every decision, not the whole text.* Each call's saved text is about 1300 tokens, most of it the unchanging introduction, the costs and the map. `render_game` keeps the lines that change (time, robot, bag, every item, the safe strip), then what the slow agent chose, how long it thought, and what happened. One whole text is included once for the layout. Ten games come to about 33 000 tokens, 13 cents a round. Alternative: every text in full, about 200 000 tokens and 80 cents a round.
- *The audit decides, not the reply.* A reply's last python block is written to `policy_round<N>.py` and passed to `audit_program`; a file that fails is recorded with the reasons and never plays. A reply that did not end normally gives no program. Both are tested with stand-ins.
- *Validation plays the reflex in the same rooms.* The file the next round reads has, per room, the program's score, the reflex's score, deaths, illegal commands, errors, time per decision and the commands tried. Alternative: the mean only, which tells the writer nothing about where it lost.
- *The dry run makes no call.* `--dry-run` writes `prompt_round1.md` and stops. It was run on ten saved Jev games to read the prompt and measure its size before any money is spent.
- *The call follows the claude-api skill's Python reference:* streamed with `messages.stream` and `get_final_message`, effort set through `output_config`, no thinking setting, stop reason checked before the text is read, dollars worked out from the usage.
- *Haiku needed no change to the call, only a price.* `firelab/models.py` sends the same request to any Claude model; the cost table had no entry for `claude-haiku-5-5`, which would have stopped the run at the first row. It has never been called for real; the first real call is on Della.
- *A spending guard in the script.* Before each writing round the script adds up Haiku's and the writer's dollars and writes no further round once they pass 1.60, so the list stays under the 2-dollar limit.

## The plain runner, provisional (Nov 26)

**What it is.** `fastenough/tasks/fire/run.py`: one command that plays random, the reflex, the reference planner or a program in the simulator and writes one row per room and agent into a folder the user names. It imports nothing from `fastenough/research`. CR asked for it to be built now and marked provisional (PLAN.md section 10).

**Why it exists.** The research runner, `fastenough/research/fire/run_rooms.py`, does two jobs: it plays agents in rooms, and it carries the experiments' extras (clocks, model calls, dollar counts, saved games). It is in `research`, which is removed at a dataset release. After that, nothing could play random or the planner. This file is the first job alone.

**Where it lives.** `fastenough/tasks/fire/run.py` (128 lines): `AGENTS`, `COLUMNS`, `play_room`, `play`, `summary`, `write`, `main`. `fastenough/tasks/fire/tests/test_run.py` (82 lines, 4 tests). `run_rooms.py` and `validate.py` are not changed.

**What "provisional" means here.** Built from the fire task alone. The settings and the two files it writes may change when a second task shows what a shared runner needs. The word is in the file's first line, in `summary.json` (`"provisional": true`) and in the README. No stored result comes from this file.

**Why this way, against the alternatives.**
- *A new small file, not `run_rooms.py` cut in two.* Every table script and three test files read what `run_rooms.py` writes. Cutting it risks changing the stored format. The cost is a second way to play the same agents; the test below holds the two to the same scores through the shared functions.
- *It calls the same functions the research runner calls:* `agents.random_agent` with the same seed (10 000 + room), `agents.reflex`, `thinkers.thinker` with a clock that is off, `programs.run_program`. It holds no game logic of its own.
- *`planner` is the research runner's `always` with the clock off.* One reference, with thinking free. No clock setting, no caution, no bag limit: those are research settings and stay in `run_rooms.py`.
- *The output folder has no default.* `--out` must be given, so a user's run never lands among the research results. A folder that already holds `rows.csv` is refused before any room is played.
- *`decide_s` is empty for random and the reflex.* Their time to decide is not measured, so no number is written. For the planner it is the measured search time; for a program, the time inside `decide`. It is recorded and not charged to the robot.
- *Simulator only, one process, no resume, no saved games.* The rule check's board, parallel rooms and the saved games stay in `run_rooms.py`.

**Tests.** Rooms 3 and 4 with 6 items: one row per room and agent with every column; the reflex and the planner score and take the same ticks as when called directly; the example program equals the reflex with nothing illegal; the summary's means and gaps; the command writes both files, refuses a folder that holds a run, and refuses to run with nothing to play.

**Checked on the stored rooms (Nov 26, 15:12).** Rooms 0 to 49 with 8 items: all 150 rows equal the stored rows in score, ticks, health and number of commands (`first_run.csv` for random and the reflex, `run1_off` for the planner). Means 0.0408, 0.5979, 0.8157. Not checked: a program on these rooms with this runner; anything on Della.

## Chunk 12a: the clock of a timed item (Nov 30)

**NOT MET AS WRITTEN: checklist item 6.** The spec asks that the truth is inside the shown range the stated share "to within 0.01, at every distance". With one $z$ it is 0.80 on average and between 0.76 and 0.82 at a single distance. The test holds one look to 0.04. CR's call: A107 (b).

**What it is.** `fastenough/tasks/fire/timed.py`: the clock alone. No room, no simulator, no item kinds yet. Spec: `llm_notes/TIMED_ITEMS_SPEC.md` sections 2 and 3.

| name | what it does |
|---|---|
| `ClockRules` | the seven settings: stage size $\gamma$, memory $\ell$, spread $\sigma$, hard limit, cover, $z$, shift |
| `stages` | the work of every stage of every phase, and which phase each stage is in |
| `chain` | $x$ for every stage from the draws; works on one clock or on many at once |
| `fit` | the log-normal fit to the time of the later stages, given $x$ now |
| `Clock` | one item: `stage`, `phase`, `ends`, `work_left`, `done`, `limits`, `shown` |

**Choices.**
- *One chain per item, through all its phases.* A bake item has 114 stages: 47 for the rise, 37 for the hold, 30 for the burn. The end tick of every stage is one `cumsum`, done when the clock is built.
- *The shift sits inside the clip.* $x_n = \mathrm{clip}(c + \rho(x_{n-1} - c) + \sigma\sqrt{1-\rho^2}\,\varepsilon_n, \pm x_{\max})$ with $c = -0.0796$. So the median phase lasts its nominal time and the hard limits stay $w / 2.8$ and $2.8\,w$.
- *$z$ and the shift are calculated, not chosen.* `clock_math.calibrate` draws 100,000 bake clocks, halves a bracket for the shift, then takes $z$ as the 0.80 point of how far the truth lies from the fitted centre. It gave $c = -0.0796$ and $z = 1.1362$. The spec's first $z$ was 1.2816.
- *The shown range is cut at the hard limits.* The truth is always inside the limits, so the cut cannot push it out of the range.
- *A look costs a table look-up.* The two factors of a range depend on the stage and the milestone only. They are worked out once and kept.
- *`ends` is the truth.* The room, the oracle and the tests may call it. Nothing an agent sees will: that is chunk 12c.
- *Late arrivals need no start tick.* They will be one more phase in front, "arrive", as the spec lists them.

**The numbers after the two fixes.** 20,000 bake clocks, seed 7.

| | before, spec section 4 | now |
|---|---|---|
| shown range as a share of the work left | 0.77 to 1.51 | 0.74 to 1.34 |
| high end over low end | 1.96 | 1.82 |
| truth inside, mean over looks | 0.85 | 0.80 |
| median phase time over nominal | 1.08 | 1.00 |
| how much one look explains | 0.43 | 0.44 |

- The range is the same share at 120, 52, 22 and 10 ticks of work left. Under 4 ticks left it widens.
- Other lengths, 100,000 clocks each, other seeds: ferment (140, 80, 80) asks for $c = -0.083$, $z = 1.137$; keep (150, 60) asks for $c = -0.085$, $z = 1.146$. One pair of numbers is used for all kinds.

**Tests.** `tests/test_timed_clock.py`, 12 tests, 3 seconds: stages add up; end times fixed by the room and unchanged by looking; phases follow each other and the share done runs from 0 to 1; hard limits never broken; median within 2 %; truth inside the range; the range the same share far and near, and one look explains under half; `Clock.shown` equals the formula and has no width in the last stage.

**Size.** 135 lines for the file, 39 new in `clock_math.py`, 117 for the tests: 291, over the 250 limit. Split into two commits, 174 and 117.

## Chunk 12b: the kinds of item, and the timed task in the room (Nov 30)

**What it is.** The second half of `fastenough/tasks/fire/timed.py`, and the timed task switched on in the room. Two commits: the rules alone, then the room. Plan: `PLAN.md` 12.1 to 12.5.

| name | where | what it does |
|---|---|---|
| `Kind`, `KINDS` | `timed.py` | bake, ferment, keep, plain: the phases, the shape of the value in each phase, and what stops the clock |
| `TimedRules` | `timed.py` | the clock's settings and the mix: 3 bake, 2 ferment, the rest plain |
| `cells_away` | `timed.py` | the walk from the robot's start until each item is in reach |
| `Timed.fits` | `timed.py` | can a kind at that distance be collected on its fastest clock |
| `Timed.place` | `timed.py` | deals the kinds, swaps the ones too far away, draws every clock |
| `Timed.value`, `Timed.tick` | `timed.py` | what an item is worth at a tick; writes it into the room's items |
| `TASKS`, `FireLabConfig.timed`, `level_config` | `env.py` | the task's name and its switch |
| `_reset_objects`, `step` | `env.py` | puts the fire out, places the clocks, asks for the values once per tick |

**Choices.**
- *The value lives where it always lived.* `Items.value` holds one number per item. `Timed.tick` writes it; nothing else in the room changed. The score, the bag and the bank are the fire task's.
- *What stops a clock is one word per kind.* `"pick"`: the clock runs only on the floor. `"bank"`: it runs on in the bag. The room calls `Timed.tick` just before a pick or a drop takes effect, so the value at that tick is the one that is fixed.
- *An item's draws do not depend on its kind.* Row $k$ of 256 draws is item $k$'s, whatever it is dealt. Changing the mix does not move the other items' clocks.
- *No fire.* The lit cell is drawn as in every task and then set back to normal. The items lie where the fire task has them.
- *Nothing new in the saved state.* The values are already in the item row. The clocks follow from the room number.
- *Too far away means a swap, not a new cell.* A timed kind dealt to an item it cannot fit swaps with the first plain item near enough. `swapped` and `unfit` are kept so that a run can report them.
- *The fit rule.* $4D + 10 \le \text{nominal ticks} / 2.8$ for a kind that stops when picked. For a kind that runs on in the bag the walk is counted twice and the 5 ticks of the drop are added. The walk back is taken to be as long as the walk out, which is rough: the robot starts at cell (9, 7), in the middle of the room, and the safe strip is rows 11 to 14.

**Counted on rooms 0 to 49.** Resets only, no episode, 5.7 seconds.

| | |
|---|---|
| furthest a kind may lie from the start | bake 13 cells, ferment 11, keep 7 |
| cells from the start to an item, 400 items | least 0, median 6, most 14 |
| rooms that needed a swap | 6 of 50, one swap each |
| timed items left too far away | 0 |

- The room is small next to the clocks: a median walk of 6 cells is 24 ticks, and a rise is 120 or 140. Whether that makes the wait too long is for the measurement in 12d.

**Tests.** `tests/test_timed_kinds.py`, 6 tests, rules alone: the mix is dealt and fixed by the room; an item's draws do not depend on its kind; a kind too far away swaps; `cells_away`; the value follows the table; the bag stops bake and not ferment. `tests/test_timed_room.py`, 2 tests in the simulator: the id, no burning cell in 50 ticks, the fire task's cells and values for rooms 0 and 7; a ferment item rises in the bag and is fixed when banked, a bake item is fixed when picked, and the score is their sum over the total.

**The fire task is unchanged.** Rooms 0 to 2 with random and the reflex through `tasks/fire/run.py`: 6 of 6 rows equal the stored rows in score, ticks, health and commands.

**Size.** Part 1: 111 lines in `timed.py` and 79 of tests, 190. Part 2: 18 lines in `env.py` and `__init__.py` and 63 of tests, 81.

## Chunk 12c: what an agent sees and can say in the timed task (Nov 30)

**What it is.** The timed task through the interface: the clock of each item in the observation, the rules in the observation and in the text, a twin setting with exact times, and the word `"ready"` on `get`. Two commits, planned as two before writing. Plan: `PLAN.md` 12.2 and 12.4.

| name | where | what it does |
|---|---|---|
| `Timed.seen` | `timed.py` | one item's clock as an agent sees it: phase, share done, a range of ticks to the end of every phase still to come, the hard limits |
| `Timed.rules_seen` | `timed.py` | the rules an agent is told: the kinds in the room, their nominal lengths, what stops each clock, 0.8, 2.8 |
| `Timed.rising`, `Timed.runs` | `timed.py` | is the item in a rising phase; does its clock run where the item is |
| `TimedRules.exact` | `timed.py` | the twin: the same clocks, the exact times shown |
| item key `clock`, top key `timed` | `interface.py`, `Session.observe` | the two above, in the dictionary |
| `split_ready`, `Session.check`, `Session.do` | `interface.py` | the word `"ready"` on `get` |
| `Session.legal` | `interface.py` | the menu keeps rising items |
| `Skills.get(ready=)`, `Skills.live` | `skills.py` | wait in reach while the item rises, then pick; rising items count as live |
| `clock_words`, `describe`, `say` | `text.py` | the same in words |

**What one item looks like.** Room 0, item 0, tick 58:

```
"clock": {"kind": "bake", "running": true, "phase": "rise", "done": 0.66, "rising": true,
          "ends": [{"phase": "rise", "ticks": [26, 51], "limits": [14, 114]},
                   {"phase": "hold", "ticks": [59, 104], "limits": [28, 226]},
                   {"phase": "burn", "ticks": [79, 128], "limits": [35, 282]}]}
```

- `ticks` is the shown range of ticks from now until that phase ends. `limits` is the least and the most any clock could take.
- The same in the text: "item 0 at (8, 6): worth 0.4 (at best 1), bake, in rise, 66 % of it done: rise ends in 26 to 51 ticks; hold ends in 59 to 104 ticks; burn ends in 79 to 128 ticks".

**Choices.**
- *Every phase still to come has its range,* not only the present phase and "worth nothing" as the plan said. An item that is rising has a window, and the window's far edge is the end of the hold.
- *Whole ticks, rounded outward.* The low end is rounded down and the high end up, so rounding never cuts the truth out. The share done is rounded to 0.01. Checklist item 32.
- *Nothing later than the present stage is used.* `Timed.seen` reads the present slowness and the end of the present stage. A test redraws every later draw and gets the same view. Checklist item 8.
- *The twin is one setting,* `TimedRules(exact=True)`. The clocks are the same because the setting is not read when they are drawn. The exact number is the count of ticks after which the phase is over. Checklist item 12.
- *`"ready"` uses only what is shown.* It waits while the present phase is a rising one, which is the key `rising`. It then picks, and the pick takes its 10 ticks.
- *The menu offers one command per item.* A rising item whose clock stops at the pick is offered as `("get", k, "ready")`. A rising item whose clock runs on in the bag is offered as `("get", k)`: picking it early costs nothing. Rising items are ordered by their best value.
- *The interface version stays 3.* A106 (f) said 4. See A109 (a).
- *The other tasks see one new key,* `"timed": None`, as each of Liane's tasks added one. No item of another task has a `clock`.

**Tests.** `tests/test_timed_seen.py`, 3 tests: the view uses no later draw and the twin shows the same clock exactly; ranges are whole ticks inside the limits and the limits always hold the truth; the observation and the text of room 0. `tests/test_timed_ready.py`, 3 tests in the simulator: `"ready"` picks a bake item at full value at the tick it stops rising plus 10, and without the word the item is taken too early; the menu holds all 8 items at tick 0 and the word is illegal off `get` and outside this task; the example program written for the fire task plays the timed room with no error.

**Size.** Part 1: 81 lines of code and 83 of tests, 164. Part 2: 36 of code and 61 of tests, 97. Together 261 inserted lines, of which 18 rewrite a line that was there.

## Chunk 12d: fast rules for the timed task, and another future for the fair oracle (Nov 30)

**What it is.** Five rules that need no model, the fields a row of results gets, and the one branch the fair oracle needs to imagine other futures. Two commits, planned as two before writing. Plan: `PLAN.md` 12.2 and 12.4. The measurement itself is not run.

| name | where | what it does |
|---|---|---|
| `reflex_by(ready=)` | `research/fire/run_tasks.py` | Liane's rule with one more word: wait by a rising item, then pick |
| `ticks_left`, `best` | `run_tasks.py` | about how long until an item is worth nothing, as shown; what it is worth at its best |
| `TIMED_RANKS` | `run_tasks.py` | the five rules, one line each: what each fetches first |
| `VARIANT`, `AGENTS`, `COLUMNS`, `play` | `run_tasks.py` | the task's fast rule is `reflex_ready`; row fields `swapped`, `unfit`, `plain_share`, `timed_saved`, `timed_value` |
| `--timed-exact` | `run_tasks.py`, `main` | plays the twin room |
| `chain(after=)` | `tasks/fire/timed.py` | a chain carried on from a given slowness |
| `Clock.redraw`, `Timed.redraw` | `timed.py` | every stage after the present one is drawn again |
| `FairOracle.redraw` | `research/fire/oracle.py` | one branch that calls it, with stream number 5 |

**The five rules.** Each is `reflex_by` with `ready=True` and a rank; the highest rank is fetched first.

| rule | rank of item $k$ |
|---|---|
| `reflex_ready` | $b_k$: the full value $v_k$ while it rises, else its value now |
| `reflex_near` | $-D_k$, the cells from the robot |
| `reflex_soon` | $-L_k$, where $L_k$ is the middle of the shown range of ticks until it is worth nothing |
| `reflex_rate` | $b_k / L_k$ |
| `reflex_errands` | first whether it is not rising, then $-L_k$ |

- For an item with no running clock $L_k$ is the ticks left in the episode.
- `reflex_errands` is one rule more than the plan had. Checklist item 21 sets a rule that waits against one that does something else and comes back.

**Choices.**
- *The rules read what an agent reads.* `ticks_left` calls `Timed.seen`, the same function the observation uses. No rule calls `Clock.ends`.
- *A redraw keeps what is known.* The stage a clock is in has its end already shown, so it stays. Every later stage gets a new slowness, carried on from the present one by the same chain. The chain is Markov, so this is the exact law of the future given what is seen.
- *A redraw does not outlive a reset.* `Timed.place` builds new clocks at every reset, and the oracle replays from reset.
- *Only running clocks are redrawn.* A bake item in the bag has stopped.
- *The oracle needs no other change.* It searches the menu and finishes with the bases `reflex` and `reflex_ready`.

**Tests.** `tasks/fire/tests/test_timed_redraw.py`, 3 tests, no simulator: a redraw keeps the past and everything shown and changes every later end; on over 1,000 clocks the redrawn truth is inside the shown range 0.8 of the time to within 0.04, as the room's own truth is; a stopped clock is not redrawn. `research/fire/tests/test_timed_agents.py`, 3 tests in the simulator: the six agents play room 0 and `reflex_ready` banks the bake item worth 8 whole, where the reflex banks no bake item; the runner plays the twin; the fair oracle's redraw changes every clock's end and nothing in the observation, and the real room scores 0.6875 again afterwards.

**Room 0, one room, not a result.** Reflex 0.484, `reflex_ready` 0.688, `reflex_near` 0.534, `reflex_soon` 0.469, `reflex_rate` 0.698, `reflex_errands` 0.438, plain items only 0.438, random 0.000. The table is in `research/fire/TASKS.md` section 11.

**Size.** Part 1: 43 lines in `run_tasks.py` and 38 of tests, 81. Part 2: 22 lines in `timed.py`, 3 in `oracle.py` and 68 of tests, 93. Together 174.

## Chunk 13: the grid version of the timed task and its two planners (Nov 30)

**What it is.** What the fire task had before any model ran: the room as a board, a search on it, and the three conditions. Three commits, 13a to 13c. Plan: `PLAN.md` section 13 and `SLIDES_PLAN_TIMED.md`.

| name | where | what it does |
|---|---|---|
| `Board` | `tasks/fire/timed_planner.py` | the floor, the items, and a table of what each item is worth at each tick |
| `Board.way` | the same | ticks walked and the cell reached, by the simulator's own route rule |
| `State`, `moves` | the same | a state, and the commands open in it with the state each leads to |
| `plan` | the same | exhaustive search: the most value that can be banked, and the commands |
| `Board.future` | the same | the same room with every later stage of every clock drawn again |
| `board_from` | the same | the board of the simulator's room as it is now |
| `save`, `load` | `design/timed_grid.py` | the 50 rooms saved once from the simulator; a board from the file alone |
| `reflex`, `known`, `ranged` | the same | the reflex, the planner with exact times, the planner with ranges, on the board |

**The search.** Four commands: get, get and wait until risen, home, home and wait until the bag has risen. Two cuts, both exact. A branch is cut when everything left at its best cannot beat the best found. A state is cut when the same place and items were reached no later with no less, and being earlier is used only when nothing left is still rising. A test compares the search with trying every sequence on 40 small boards.

**The planner with ranges.** At each decision it draws $K = 8$ futures. Each keeps the stage every clock is in and draws every later stage again. Each command is scored by the best that can follow it in each future. The command with the best mean is done, and it looks again.

**Is the board the simulator?** The reflex on the board equals the reflex in the simulator in 50 of 50 rooms, in score. Two things had to be put on the board for that: the robot starts half a square left of the centre of its square, so a first step right takes 6 ticks and a first step left 2; and the reflex walks home with a bag even when it is worth nothing.

**Rooms 0 to 49 on the board.** Clock off, thinking time not charged.

| agent | mean score | gap to the reflex, 95 % interval | rooms ahead |
|---|---|---|---|
| random, in the simulator | 0.003 | | |
| reflex | 0.562 | | |
| planner with ranges, $K = 8$ | 0.917 | +0.355, +0.307 to +0.404 | 50 of 50 |
| planner with exact times | 0.959 | +0.398, +0.351 to +0.444 | 50 of 50 |

- The three conditions hold with the starting settings. No setting was changed.
- Knowing the exact times is worth 0.042 over seeing ranges. The spec's checklist item 18 asked for 0.05 to 0.20, so that one is just missed.
- One plan with exact times takes about 0.03 seconds. The 50 rooms take 4 seconds with exact times and 53 seconds with ranges, on 8 processes.

**Size.** 13a: 113 lines and 69 of tests. 13b: about 100 and 15. 13c: about 45 and 31. Each commit under 250.

## Chunk 14: the planners in the simulator, the two checks, the pictures and the deck (Nov 30)

**What it is.** Steps 5 to 7 of `SLIDES_PLAN_TIMED.md`: the board's planners played in the simulator, the two checks the fire deck had, and the slides. Two commits, 14a and 14b.

| name | where | what it does |
|---|---|---|
| `do` | `research/fire/timed_planners.py` | one of the board's four commands done in the simulator; "home, ready" is walk, stand while the bag rises, drop |
| `run` | the same | asks a planner for one command on the board of the room as it is now, does it, asks again; keeps the seconds each decision took |
| `planner_shown`, `planner_shown_bag1`, `planner_known` | `research/fire/run_tasks.py` | three agent names; two new columns `think_mean`, `think_max` |
| `Once` | `design/timed_grid.py` | plan once on the first forecast, then follow the plan |
| `play(..., charge)` | the same | thinking time charged before every command; once only for `Once` |
| `--out` | the same | adds every room's score to a csv: room, agent, charge, score |
| board against simulator | `research/fire/scripts/timed_summary.py` | for every agent played in both: rooms with the same score, and the seconds per decision |

**Is the board the simulator?** Rooms 0 to 49, score per room.

| agent | board | simulator | rooms equal |
|---|---|---|---|
| reflex | 0.562 | 0.562 | 50 of 50 |
| planner on what is shown | 0.890 | 0.890 | 50 of 50 |
| the same, bank after every pick | 0.728 | 0.728 | 50 of 50 |
| planner that knows every end time | 0.959 | 0.959 | 50 of 50 |

- One difference was found and fixed. A drop that ends exactly on tick 500 counted on the board and not in the simulator, where the episode ends first. Room 27, bank after every pick, lost 0.125 to it. The board now needs a drop to end before the last tick (`timed_planner.py`, `moves`).

**Check 1: thinking time charged, on the board.** Seconds charged per plan against mean score.

| | 0 s | 0.5 s | 1 s | 2 s | 3 s | 5 s | 10 s |
|---|---|---|---|---|---|---|---|
| think before every command | 0.890 | 0.826 | 0.755 | 0.619 | 0.448 | 0.275 | 0.024 |
| plan once, then follow the plan | 0.834 | 0.820 | 0.796 | 0.805 | 0.828 | 0.848 | 0.763 |

- The reflex is 0.562. Thinking before every command is level with it at 2 s and below it at 3 s.
- Planning once does not fall with the charge up to 5 s. The timed items are still rising in the first seconds, so standing still at the start loses little, and a later forecast has narrower ranges. In the fire task planning once fell from 0.85 to 0.72 at 2 s.

**Check 2: seconds for one plan.** `results/slides_dec01/time_planner.py`, laptop, 10 rooms per size, one plan at tick 0 on what is shown. Rooms with other than 8 items are made for timing only.

| items | 6 | 8 | 10 | 12 | 14 |
|---|---|---|---|---|---|
| middle | 0.03 s | 0.11 s | 0.46 s | 3.2 s | 17.5 s |
| most | 0.07 s | 0.17 s | 3.9 s | 41 s | over 120 s in 1 room |

- In the simulator at 8 items a decision took 0.11 s on average and 0.78 s at most. The timing ran while the simulator used two cores.

**Size.** 14a: 49 lines new file, 13 in the runner, 12 of tests. 14b: about 40 in `timed_grid.py`, 14 in the summary script, 9 of tests. Picture scripts and slides are outside the repository, in `G:/iw-thinking-fast/results/slides_dec01`.

## Chunk 15: task 8 on the grid version, a trial (Nov 30)

**What it is.** The first step of the fire order for task 8, a delicate object in hand: rules tried on a board before anything is built in the simulator. Plan and numbers: `SLIDES_PLAN_DELICATE.md`. Nothing in the simulator.

| name | where | what it does |
|---|---|---|
| `Board.cups`, `spill`, `slow`, `speed` | `tasks/fire/timed_planner.py` | which items are cups, the share of its best value a cup loses per tick walked fast, how many times slower slow walking is, and whether the search may choose |
| `State.cups` | the same | the cups in the bag: item, ticks walked fast with it, its value when picked |
| the word `"slow"` | `moves`, the same | offered last on every command while a cup is in the bag |
| `load`, `reflex_slow`, `one_speed`, `allows` | `design/delicate_grid.py` | a saved room with cups; the reflex that walks slow with a cup; a planner held to one speed; the most a room allows at one speed or choosing |

**The rule, in maths.** A cup $k$ picked at value $v_k$ and carried for $F_k$ ticks of full-speed walking is banked at $\max(0,\ v_k - s\,F_k\,V_k)$, with $s$ the spill rate and $V_k$ its best value. A slow walk of $c$ cells takes $4c\,m$ ticks, with $m$ the slow factor, and adds nothing to $F_k$.

**What the trial says.** Rooms 0 to 49, timed clocks under the cups, every time known.

- Choosing the speed per trip adds 0.003 to 0.038 over the better fixed speed with 3 cups, and 0.032 to 0.065 with 5.
- It adds the most where the two fixed speeds tie.
- With no clock under it, always slow scores 1.000 at slow factor 2. The task list's "no pressure by itself", measured.

**Size.** About 45 lines changed in `timed_planner.py`, 95 in `delicate_grid.py`, 40 of tests. Under 250.

## Chunk 16: the reflex acts while the plan is made (Nov 30)

**What it is.** The third line of the fire task's check 1 (`gate.thinker` with `moving=True`), on the timed board. It is also RRARA's shape with a planner in the slow seat. Board only.

| name | where | what it does |
|---|---|---|
| `steps` | `design/timed_grid.py` | a walk one cell at a time, with the ticks of each step |
| `body` | the same | the reflex acts until a thought ends. `cut=False`: a command under way is finished. `cut=True`: a walk stops where it is, and no pick or drop begins after the thought has ended |
| `play_moving` | the same | a thought of `charge` ticks is made on what is shown when it begins, from the state the planner expects when it ends; the reflex acts meanwhile; then the plan's first command is done, and the next thought begins |
| `planner_shown_moving`, `planner_shown_moving_cut` | the same | the two agent names |

**The four ways of using a plan that takes time.**

| seconds charged per plan | 0 | 0.5 | 1 | 2 | 3 | 5 | 10 |
|---|---|---|---|---|---|---|---|
| stand and think before every command | 0.890 | 0.826 | 0.755 | 0.619 | 0.448 | 0.275 | 0.024 |
| plan once, then follow the plan | 0.834 | 0.820 | 0.796 | 0.805 | 0.828 | 0.848 | 0.763 |
| the reflex acts meanwhile, its walk cut short | 0.890 | 0.803 | 0.782 | 0.731 | 0.683 | 0.659 | 0.621 |
| the reflex acts meanwhile, never cut short | 0.890 | 0.662 | 0.666 | 0.653 | 0.668 | 0.657 | 0.613 |

- Rooms 0 to 49, board, reflex 0.562. Held-out rooms 50 to 99, reflex 0.619: walk cut short 0.905, 0.836, 0.801, 0.732, 0.705, 0.669, 0.630; never cut short 0.905, 0.669, 0.667, 0.651, 0.670, 0.654, 0.637.

- **Which way is best depends on how long a plan takes.** Under 1 s: stand and think. From 1 s: plan once. Acting meanwhile with the walk cut short is never the best, but it is the only one of the four that looks again during the run and never falls below the reflex.
- **Never cutting a command short loses most of the planner's gain at any thinking time above zero.** The reflex's command runs whole during every thought, so about every other command is the reflex's. Here that cannot be undone: the reflex picks a rising item on arrival, which stops its clock at a low value. In the fire task a wrong move cost time; here it destroys value.
- This is the rule of RRARA version 1 on Nov 23 (a command under way is never interrupted, A89), and the Nov 23 result had the same shape: RRARA version 1 stayed close to the reflex.

**Size.** About 55 lines in `timed_grid.py`, 9 of tests.

## Chunk 17: the timed task's settings tried on the grid version (Nov 30)

**What it is.** One row per setting, the same rooms and agents, as Liane's tasks have for theirs and as the fire task's rules were searched. Nothing in the task changes.

| name | where | what it does |
|---|---|---|
| `SETTINGS` | `design/timed_settings.py` | nine settings: the task, two values of $\sigma$, holds, rises, the mix |
| `use` | the same | puts a setting in force in the process: lengths into `timed.KINDS`, $\sigma$ and the mix into the rules |
| `one`, `main` | the same | one agent in one room under one setting; the table |

Rooms 0 to 49, board, thinking time not charged except in the column that says so.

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

- **Every row passes the three conditions.** The smallest gap is +0.230.
- **$\sigma$ sets what not knowing costs:** 0.031, 0.069, 0.105 at $\sigma$ = 0.25, 0.55, 0.85. For each $\sigma$ the shown range was calculated again to hold the truth 80 % of the time.
- **Short holds and more timed items make the room hard even with exact times:** full marks in 3 rooms and in 1, against 16.
- **Looking again matters most when the rise is slow:** planning once scores 0.780 there against 0.901 for the planner that looks again, a difference of 0.121. As the task is, the difference is 0.056.
- **Charged 2 s before every command, the planner is close to the reflex in every row:** from 0.037 below it to 0.096 above.

**Size.** 80 lines and 28 of tests.

## Chunk 18: the grid version of Liane's six tasks, in one file (Dec 1)

**What it is.** A room that plays fire, alarm, glass, wind, flood, people and extinguisher with no simulator. It is not a second copy of the rules. It is the simulator's own inner env with kinder taken out from under it.

**Why it can be done this way.** The rule files know only cells and ticks. The env's `step` hands the base move to kinder with `super().step(action)` and does everything else itself (`tasks/fire/env.py:482-563`). So a class placed between the env and kinder in Python's method order receives that call. Nothing of the env is copied or edited.

```
fastenough/design/
  rooms_grid.py          <- new: Base, Point, Room, make, play, main
  test_rooms_grid.py     <- new: 10 tests, none starts the simulator
fastenough/tasks/fire/
  env.py                 read, not changed
  skills.py, interface.py, agents.py     run on a Room unchanged
fastenough/research/fire/
  run_tasks.py           its agents run on a Room unchanged
```

| name | where | what it does |
|---|---|---|
| `Base` | `design/rooms_grid.py` | the robot as a point with kinder's pose type |
| `Point` | the same | what kinder does for the env: the same clip of the move (`base_env.py:523`), the same pose addition (`base_env.py:563`), a move refused if it leaves the grid, enters a blocked cell, or touches the shut door |
| `Room` | the same | `class Room(ObjectCentricFireLab3DEnv, Point)`. Its method order is Room, the env, Point, kinder. It builds the rule objects as the env's `__init__` does, without pybullet, and blocks the cells the simulator blocks (`gate.FURNITURE` and the partitions) |
| `make`, `play`, `main` | the same | a room with its `Skills`; one episode of a `run_tasks.py` agent; a table of rows |

**Check against the simulator.** Rooms 0 to 49, the agents Liane stored: random, the reflex, each task's fast rule. Equal means the same score, ticks, health and number of commands.

| task | agents | episodes equal to the simulator's stored rows |
|---|---|---|
| fire | random, reflex, reflex_ratio, reflex_batch | 200 of 200 |
| alarm | random, reflex, reflex_alarm | 150 of 150, with the door's hold; 135 of 150 without it |
| glass | random, reflex, reflex_step, reflex_sweep | 200 of 200 |
| wind | random, reflex, reflex_wind | 150 of 150 |
| flood | random, reflex, reflex_wet | 150 of 150 |
| people | random, reflex, reflex_items_first | 150 of 150 |
| extinguisher | random, reflex, reflex_spray, reflex_guard | 200 of 200 |

**The door's hold (A124).** The 15 alarm episodes that differed at first all differed after the door shut. In the simulator the door shuts as soon as the centre of the base has left the doorway's cells (`env.py:525-527`). The base is 0.55 m deep, so its back half is still in the doorway. Every later move is refused as a collision and the robot stands until the episode ends. Seen in kinder on room 36: the reflex's `home` returns "blocked" at tick 114 at $(0.2, -0.1)$ and the run ends on 0.267; without the hold the same reflex banks 0.833. `Room(trap=True)` is the default and has the hold, so the board equals the simulator. `Room(trap=False)` leaves it out.

**What it is not.** It is about as fast as the simulator, not faster: an episode is about 1 s on the laptop on battery. Nearly all of an episode's time is the rule code and the route search, not pybullet. What it gives is the check above, rooms that can be copied, and no pybullet in the way of a planner.

**Size.** 140 lines and 70 of tests.

## Chunk 19: a planner for the rooms (Dec 1)

**What it is.** The fire task's planner (`gate.plan`, `tasks/fire/planner.py`) written once more so that it also knows a door, pieces of glass, wind, water and a person. Every order of commands on tables of the future. Not for the extinguisher: a spray changes the fire, so there is no table.

**Preconditions (rule 2).** The search rests on these. Each is compared with the tasks.

| the search assumes | holds for | breaks for |
|---|---|---|
| the hazard never depends on the robot, so its future is one table | fire, alarm, wind, flood, people | extinguisher: not planned. Glass: the pieces change only by a sweep, which is in the state |
| being earlier is never worse | all five: fire, water and the door only take away | none found |
| one forecast stands for the future | fire, as on Nov 23 | wind (embers jump and are not forecast; the turn is not forecast), alarm (the hour is one guess). The planner looks again before every command |
| a walk follows the route found at its start | the planner's tables | the simulator finds the route again after every cell. As for the fire planner |

```
fastenough/design/
  rooms_planner.py       <- new: Seen, State, value, reach, walk, act, options, plan, spread, seen_now, true_tables, seen_true
fastenough/research/fire/
  rooms_planners.py      <- new: run, play, main (--task, --agent, --charge, --simulator)
```

| name | where | what it does |
|---|---|---|
| `Seen` | `design/rooms_planner.py` | the room as tables: when each cell burns and gets wet, when the door shuts, where the pieces lie, what each item is worth now |
| `State` | the same | cell, tick, health, bag, banked, items taken, a person along, cells swept |
| `reach` | the same | from the robot, the best way to every cell at once. Fewest pieces first, then least time. Keeps out of cells that burn on arrival, pieces, the shut door, and the doorway when the door would shut on the robot |
| `act` | the same | the state after `("get", k)`, `("home",)` or `("clear", cell)`, each get and home also through fire and over glass |
| `plan` | the same | `gate.plan`'s search: the same bound, the same rule for dropping a state that an earlier one beats |
| `seen_now` | the same | the tables from what is shown now. The forecast is A123 |
| `true_tables`, `seen_true` | the same | the room's own future, read off a second `Room` played to the cap. The reference |
| `run`, `play`, `main` | `research/fire/rooms_planners.py` | one command at a time, on the board or with `--simulator`; `--charge N` makes every decision cost N ticks standing |

**Check against the fire planner.** On the fire task, same room, same forecast: the same best value and the same commands as `planner.plan` (rooms 0 and 1: 31.96 and 36.8 for both; 682 and 6,333 search steps against 586 and 6,102). A test holds this.

**Size.** 330 lines in two parts, the search and the tables; 115 for the runner.

## Chunk 20: three more task ideas tried on the timed task's grid version (Dec 1)

**What it is.** CR asked at 09:50 which ideas of the task list are changes of fire or of the timed task, and for the reflex, the planner and the three conditions on some of them, task 8 included. These three need no new board.

```
fastenough/design/
  variants.py            <- new: load, random_score, Calls, agents, score, main
  delicate_grid.py       task 8's trial of Nov 30, used as it is
  timed_grid.py          the timed board, used as it is
```

| name | where | what it does |
|---|---|---|
| `load` | `design/variants.py` | a saved room as one of three boards: `cups` (3 cups, 1 % a tick, slow 4 times), `spoil` (5 "keep" items and 3 plain), `calls` (the timed task as it is) |
| `random_score` | the same | the fire task's random agent on the board: go to item k, go home, pick, drop, wait, each equally likely |
| `Calls` | the same | the planner on what is shown, asked at most K times a run; the reflex acts when no plan is left |
| `main` | the same | every agent on 50 rooms, with `--charge` for thinking time |

| idea of the task list | board | what changes |
|---|---|---|
| task 8, a delicate object in hand | `cups` | 3 of the 8 items spill at full speed; a slow walk is offered |
| task 3, ice and soup | `spoil` | items start at their best and only fall; nothing rises |
| task 14, a fixed number of model calls | `calls` | nothing in the room; the planner is asked K times |

**Also read, not run again:** task 2's "two ways out" was on the fire board on Nov 22 (`gate.LAYOUTS["two_wide"]`, rows in `results/firelab_gate/clock_seeds_fast.csv`, with the pick rule of that day): random 0.02, reflex 0.52, planner 0.66, gap +0.14 with interval +0.06 to +0.22. That is under the 0.15 line.

**Size.** 120 lines.

## Chunk 21: the grid version and the planner on the joined code (Dec 7)

File map, the two files changed marked:

```
fastenough/design/
  rooms_grid.py        docstring only: the door hold no longer fires in play
  rooms_planner.py  <  step_ticks, reach
  test_rooms_grid.py < the door test replaced, a step test added
```

- The grid version runs the env's own `step`, so Liane's two fixes of Dec 2 came with the join and it needed no change: it equals the simulator on 1,200 of 1,200 stored runs, and on 300 of 300 of her three new tasks.
- The planner keeps its own model of walking and of the door, so that had to follow the fixes.
  - Walking: `step_ticks(slow_a, slow_b)` counts ticks of `step / slow` each, the first half of the cell at the slow of the cell left, the second half at the slow of the cell entered. 4, 8, 6, 6. The test holds it to the room.
  - Door: `reach` refuses a step into a doorway cell from outside once the door's tick has come, and no longer refuses a step out of one. A robot in the doorway at that tick keeps every way open, since the door waits for the whole base.
- `Point.step` keeps the rule "a base that touches the shut door is refused". It is what the simulator does; after the fix nothing in play reaches it.
## Chunk 22: the timed planner with a cap on its search (Dec 7)

(Chunk 21 is the join with Liane's branch, on the local branch `merge-check-dec07`.)

File map, the files of this chunk marked:

```
fastenough/tasks/fire/
  timed_planner.py   <  plan: limit, spent (10 lines)
fastenough/design/
  timed_grid.py         unchanged: load, play, forecast, reflex are used
  timed_anytime.py   <  new: Capped, one, main (101 lines)
  test_timed_anytime.py < new: 3 tests (27 lines)
```

- What the plot of Dec 7 could not show: it stood the robot still for $t$ seconds and then gave it the full plan. Two things were tied together that an anytime thinker sets apart: how long the robot waits, and how much thinking the answer got.
- `plan(board, start, max_bag, limit, spent)`: the search is depth first with a bound, and it writes down the best plan every time it finds a better one. `limit` stops it after that many states. So the planner is an anytime thinker as it stands, in the sense of Dean and Boddy 1988: stop it at any point and it has an answer.
- `Capped(cap)`: the planner on what is shown (`timed_grid.shown`), with the cap. No plan by the cap: the reflex's command. The search ended by itself with no plan: nothing is worth doing, as before.
- The table is cap by charge. Charge 0 across the caps is answer quality against search. No cap across the charges is the Dec 7 curve again, which checks the new file against the old rows. A thinker of a given speed, $n$ states a second, given $c$ ticks, is the cell with cap $n c / 10$: it is told its time before it starts, which the papers call a contract.
- Preconditions (rule 2): the cap counts states, not seconds, so a result in seconds needs a stated speed. The planner plans for the state it will be in after the wait, so it must know the wait before it thinks. A thinker stopped without warning is not played here.

## Chunk 23: the posting trial, a first look at whether Opus has an early answer (Dec 8)

File map, the files of this chunk marked:

```
fastenough/research/fire/
  models.py          <  POSTING, POST, posts_from, Claude.ask_posting, Fake.ask_posting (70 lines)
  model_agents.py    <  model_posting, and its name in AGENTS (29 lines)
  posting_report.py  <  new: calls, spread, main (66 lines)
  tests/test_models.py, tests/test_model_agents.py  <  4 tests (80 lines)
```

**On paper first.**

- The question: when Opus is asked what to do next, how many seconds pass before it has written a usable pick, and is that first pick the same as its last?
- What is asked: the usual text of the room and the lettered options, plus one instruction: write `PICK: <letter>` at once, reason in a few short lines, write a new `PICK:` line whenever the choice changes or is confirmed, end with `FINAL: <letter>`.
- What is logged for each call: the second the first visible text arrived, each pick with its second, the second the call ended, whether a thinking block came first, tokens.
- What the robot does: it acts on the last pick, and stands for the time charged, as the existing agent `model` does. Nothing is cut short in this trial. It measures; it does not yet stop the model early.

**What its result rests on (rule 2), and what could break it.**

- Opus's thinking cannot be switched off (`models.py`, top). At low effort it may think before writing anything, so the first pick may come late. The trial logs when a thinking block begins, so this shows.
- A pick written before reasoning may be a guess that the model would have written anyway; agreement of first and last pick does not show the pick is good. Scoring each pick with the search program on the grid is the next step, not in this chunk.
- Asking for picks may change the final answer, for better or worse. The stored Opus row (0.861 on 50 rooms, 0.15 s charged) is the comparison, but 3 rooms cannot show a difference.
- Seconds are measured where the call is made, on Della, through the direct API. Network time is inside them.
- A pick is timed at the piece of text that completed it; a letter at the very end of the text so far waits one piece, because the next piece could turn it into a word.
