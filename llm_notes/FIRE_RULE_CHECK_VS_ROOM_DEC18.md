# Fire: the planner on the rule check's own world against the planner in the room (Dec 18 2026, Della)

Written by a helper (Claude) on della-vis1, 10:20 to 10:40 EST, for CR. No code was changed; `gate.py` is closed.
Every time is Della's `date`.

## The question

Commit cd45073 (gate.py counts a walk and a wait as the room does) left the fire task's planner ("always": plan
before every command, clock off, caution 1.0) agreeing with the 3D room in 46 of 50 rooms when played on the rule
check's own world (`fastenough/tasks/fire/gate.py`: gate.World through `agents.GateSkills`), while the grid version
agrees with the 3D room in 100 of 100 rooms. Stored rows:

- rule check's world: `fastenough/research/fire/results/firelab_gate/rule_check_dec18/rule_check_after.csv`
  (planner mean 0.8306, reflex 0.5979, random 0.0408, rooms 0 to 49);
- 3D room: `fastenough/research/fire/results/firelab_sim/planner_dec18_sim_rooms_0/rows_000.csv` (0.8172);
- grid version: `fastenough/research/fire/results/firelab_sim/planner_dec18/grid_after_rooms_0.csv` (0.8172; equal
  to the 3D room in score, ticks, health and commands in 50 of 50 rooms, and in 50 of 50 on rooms 50 to 99).

Score differs in rooms 6, 10, 12, 23; ticks alone in rooms 17, 29, 31, 36, 41, 45. The reflex rule agrees in 50 of 50.

## What was run

Script (session scratchpad, not in the repository): the same `thinkers.thinker(body, Clock("off"), caution=1.0)`
on two bodies, `GateSkills(gate.make_world(Task(items=8, values=(1,2,3,5,8), layout="one_wide", clearance=True,
reach=1, bag=True, hp_loss=2.0), room))` and `Skills(rooms_grid.Room("fire"))`, with the body's cell, health, bag and
score recorded after every command and the thought records kept (what the planner saw, its plan). Rooms 0 to 49.
Logs: `/scratch/gpfs/TSILVER/cr7998/dec18/fire4/all/room_NNN.txt` (one file per room), `.../all/summary.json`.

The reproduction equals the stored rows in every room: my rule check's world rows equal `rule_check_after.csv`
in (score, ticks) in 50 of 50; my grid rows equal `grid_after_rooms_0.csv` in 50 of 50. So the 3D room was not run
again (the grid version is the 3D room in 100 of 100 stored rooms).

The two worlds hold the same facts in every room: the fire history (`gate.fire_history` against
`rooms_planner.true_tables(Room)`) differs in 0 cells in 50 of 50 rooms; the items, their values and the end tick
are the same; at the thought before the first parting command the planner saw the same board in both worlds (tick,
cell, health, bag, banked value, forecast end, burning cells, item values) and made the same plan, in all 4 rooms.

## Where they part: the first command whose outcome differs

| room | command | plan's first action | rule check's world | grid room (= 3D room) | end |
|---|---|---|---|---|---|
| 6 | 1 | get 2, no fire | done at tick 102, cell (7,6), health 100 | FAIL "no route" at tick 72, cell (6,2): the next cell of the plan's path, (7,2), caught fire at tick 65 | 0.9158/249 vs 0.9212/249 |
| 10 | 1 | get 2, no fire | done at tick 66, cell (13,1), health 100 | FAIL "no route" at tick 44, cell (11,2): the next cell (12,2) caught fire at tick 31 | 0.9471/315, health 68 vs 0.9588/307, health 66 |
| 12 | 5 | get 7, no fire | done at tick 138, cell (7,3), health 100 (went round the fire) | FAIL "no route" at tick 108, cell (10,3): the next cell (9,3) caught fire at tick 101; the new plan goes through fire, health 84 at tick 130, 2 after item 3, dies at tick 185 with 7 items in the bag | 0.6857/213 vs 0.0000/185 |
| 23 | 6 | get 7, no fire | done at tick 248, cell (7,8), health 90: walked the 8-cell route by column 7 (shortest by the fire as it is now) | done at tick 252, cell (7,9), health 100: walked the plan's 9-cell path by column 8 (the forecast said column 7 would burn) | 0.9073/269 vs 0.9036/265 (item 7 picked 4 ticks later is worth 0.08 less) |

The six tick-only rooms (17, 29, 31, 36, 41, 45; score 0.0 in both): the last command is a "home" that ends with
the episode over (health 0 or the coverage end) with the bag unbanked. The rule check's world counts the whole
command (`gate.spend` and `driving.drive` add all the ticks; health ends at -2 to -6 in rooms 29, 31, 36, 45); the room stops stepping on
the tick the episode ends (`Skills.wait/_drive: while not self.over`). So the rule check's tick count is 1 to 3
higher: 295/293, 139/137, 223/220, 136/135, 208/205, 297/294. Room 36 also parts earlier (command 3, the same
"no route" mechanism as above) but ends on 0.0 in both.

In 6 more rooms (8, 14, 19, 30, 37, 43) a command parts the same way (one world fails with "no route" where the
other walks on, or fails at another cell) and the two come back to the same score and ticks (room 19 to a different
health, 60 against 76). So the two ways of walking part in 16 of 50 rooms, and the end differs in 10.

## The cause: one planner, two bodies

The planner is the same (`fastenough/tasks/fire/planner.py: plan`, counted with `gate.act`), and the forecast is the
same (`gate.forecast` from `board_from` in the room, from `GateSkills.believe` on the rule check's world; they were
equal at every parting). What differs is how the first action of the plan is carried out:

- In a room (`thinkers.thinker`, `of_room = hasattr(body, "inner")`), `thinkers.follow` walks the cells the plan
  counted (`planner.path_of`: `gate.route` with foresight on the forecast board), one `body.walk` per cell with
  `cross=False`. If the next cell of that path has caught fire since the plan was made, `Skills.route` finds no
  fire-free way to that one cell, the command fails with "no route", and the planner thinks again from where the
  robot stands (rooms 6, 10, 12). Since Dec 18 (commit cd45073's `follow`) this is the only way a room's skills are
  driven, so that the plan's tick and health are the room's (`test_rooms_grid.py`,
  `test_given_the_real_fire_the_fire_planner_counts_every_command_as_the_room_plays_it`).
- On the rule check's own world (`thinkers.thinker`, the `else` branch: "the rule check's own board: gate.thinker
  hands the action over, and this is its port"), the action is handed to `GateSkills.get`/`home`, that is
  `gate.act` -> `gate.walk(foresight=False)`: a breadth-first route on the fire as it is now, recomputed after every
  cell, never failing while any fire-free route exists. So it walks round a cell that has just caught fire without a
  new thought (rooms 6, 10, 12), and it takes the shortest route by the fire now rather than the plan's path, which
  the forecast had made longer (room 23: column 7 in 8 cells against the plan's column 8 in 9 cells).

So the difference is not in the world's rules (fire, items, pick, drop, ticks, health, the start point, the end are
equal in every room) and not in the planner. It is in the body on the rule check's own world: the "always" agent's
command is carried out the Nov 23 way there (`gate.thinker`'s way: hand the action over, re-route freely), and the
Dec 18 way in rooms (walk the plan's path, stop at fire). The 3D room and the grid version share the Dec 18 way,
which is why they agree in 100 of 100.

Two smaller points, neither changes a score:

- The end of an episode: `gate.spend` and `driving.drive` count every tick of a command even after the episode is
  over; the room stops at the end. Ticks differ by 1 to 3 in the 6 rooms above, health goes below 0 on the rule
  check's world (the room clamps at 0).
- The saved record of what the planner saw (`thinkers.seen`) shows a picked item's value still draining on the rule
  check's world (`gate.value` reads the fire history, room 12: item 0 shown 0.0 against 1.0 in the room, which freezes
  a bagged item's value). The plan does not read that value (the item is in `taken`, its worth is in `held`), so the
  plans were equal.

## Is it written down?

`llm_notes/ASSUMPTIONS.md` has no entry for it. A66 (Nov 22) lists the rule check's simplifications of the world
(one cell a step, pick from the item cell, and so on; most since removed), A77 (Nov 23) the copies of the agents on
`GateSkills`, and cd45073's message the Dec 18 change of the count. The one place it is written is the code comment
in `fastenough/tasks/fire/thinkers.py` (the `else` branch quoted above) and `follow`'s docstring ("Until Dec 18 2026
the action itself was handed over ... Now the room walks the cells the plan counted"). That `follow` is used for
rooms only, and that the rule check's own world therefore plays the Nov 23 body, is not written anywhere as a known
difference. It should be, whichever option CR takes.

## What would make them agree (options for CR; nothing chosen, nothing changed)

1. Drive the rule check's own world the Dec 18 way too: in `thinkers.thinker` use `follow` for `GateSkills` as for
   a room's skills (`GateSkills` has `walk`, `pick`, `drop`; `follow` needs nothing a room has that it lacks). Then
   the rule check's 50 rooms should equal the 3D room's in score (the 1 to 3 end ticks of the six rooms would stay
   unless `GateSkills` stops counting at the end). `gate.py` itself stays closed; the change is one line in
   `thinkers.py` and the stored `rule_check_after.csv` would be remade (expected mean 0.8172 in place of 0.8306).
2. Keep the rule check's own world as the Nov 23 check it was (a free upper check, its body re-routing without a
   thought) and write the difference down in `ASSUMPTIONS.md`: the planner there is the same search but a body that
   walks round new fire without a new thought, worth +0.013 on rooms 0 to 49 (0.8306 against 0.8172), 4 rooms of 50.
   The reflex rule is not touched by this (it re-routes in both worlds, 50 of 50 equal).
3. Make the room's body re-route as the rule check's does: in `follow`, when the next planned cell has caught fire,
   walk round it (`body.walk(goal of the command)`) instead of failing. This undoes part of the Dec 18 fix for the
   flood (the plan's tick and health would again not be the room's whenever a route changes), so it is the option
   that costs most; written here only because it is the third way to the same numbers.

Checklist condition 6 for fire stays "part" until one of these is taken: the planner runs in the 3D room, and the
grid version gives the 3D room's score, ticks, health and commands in 100 of 100 rooms; the rule check's own world
gives the 3D room's score in 46 of 50 (ticks in 40 of 50) for the reason above.

## Not verified

- The 3D room was not run again today; the 3D room's rows are the stored `rows_000.csv` (Dec 18 morning, laptop),
  which equal today's grid rows in 50 of 50.
- Option 1 was not tried (no code change allowed); "should equal" is my reading of the mechanism, not a run.
- The ticks of the six rooms after the end were read from the logs, not from a separate test.
