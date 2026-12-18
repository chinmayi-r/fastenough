# Assumptions of the planner on burst, lockdown, combo and the extinguisher (Dec 18; decided without CR, to review)

Written by the Dec 18 helper `planner_more` in its own file so that no two writers touch ASSUMPTIONS.md at once; the
main session may fold these into ASSUMPTIONS.md under the same numbers.

- **A138 (Dec 18; the planner on the composed tasks; decided without CR, to review).** (a) Lockdown: the alarm is hidden,
  so the planner forecasts no door until the alarm sounds (`door = inf`); once it sounds the deadline is known and the
  door is forecast at it, as in the alarm task. The `--alarm early|middle|late` setting has no effect before the alarm
  sounds in this task. (b) Burst: the robot is told nothing of water until the pipe bursts, so the planner plans the fire
  task until a wet cell is shown; from then on the water is forecast from the wet cells as in the flood task (one cell
  per 30 * 0.015 / (p * caution) ticks). The cheat planner's tables hold the burst (the room is played forward at reset).
  (c) Combo: the alarm, glass and people rules of the three tasks, planned as each is alone; the alarm assumption used for
  the stored rows is `--alarm early`, the alarm task's own setting, not tried against middle or late.
- **A139 (Dec 18; the planner on the extinguisher; decided without CR, to review).** A spray changes the fire, so the
  search carries the sprays made so far in its state and reads the fire off the table those sprays leave
  (`rooms_planner.sprayed`). (a) A spray aimed at a cell takes effect `spray_ticks` after it begins and resets every
  cell of the 5 x 5 square around the target that the table has burning by then, never the fire's first cell. (b) Outside
  the square the table is unchanged. Inside, a reset cell catches again from each burning neighbour outside the square
  one front step later (max(neighbour's tick, the spray's tick) + the forecast's ticks per cell in that direction), and
  from there the front crosses the square at the forecast's pace (caution 1.5: 20 ticks a cell; the cheat planner is
  given the same caution for this one purpose). (c) What an item lost before the spray stays lost (`paid`); the spray's
  last tick costs no health in a cell it resets, as in the room (the room puts the fire out before it takes health).
  (d) The episode's end tick is left as without the spray; the room ends later, if anything. (e) A spray that resets
  nothing is refused by the search; sprays are offered only where the three most valuable items on the floor lie; the
  extinguisher is taken only while items are left on the floor. (f) The cheat planner's tables are the room's own
  future only until a spray has been made; from then on they are made again at every decision from a copy of the room
  played forward with no further spray (`rooms_planner.true_now`), and the plan's own sprays are forecast by (a) to (d).
  This needs the grid version's room (the copy is `copy.deepcopy`); the cheat planner is not run in the 3D room.
