# Plan: task 8, a delicate object in hand, step for step with the fire slides

Written Nov 30, 13:10, on CR's "then go to 8 and figure out how to integrate". A plan and a trial on the grid version. Nothing is built in the simulator.

## 1. In short

- Task 8 has no code in the simulator. Its choices are in PLAN 11.3 and none is decided.
- The task list says it: this task has no pressure by itself. It needs a clock under it. Which clock is the integration question.
- I followed the fire order. Grid version first, rules tried there, simulator only after you choose.
- **What the trial says so far:** with slow walking 2 times slower, walking slow all the time is as good as choosing the speed. The cups then add nothing of their own. Section 4 has the numbers, and the settings where that changes.
- I have not picked a clock, a spill rate or a slow factor. Section 6 lists what is yours to decide.

## 2. What the task list says, and what the room already has

- The doc: "A full cup spills unless the robot slows down. LLM alone: no pressure by itself. Reflex alone: one fixed speed is either too slow or it spills."
- So the task's own claim is: **both fixed speeds lose to choosing the speed per trip.** That is the slide this task has and fire did not.
- The room can already slow the robot. It divides the move by a factor for wading and for walking with a person (`env.py:486-493`).
- A word on the end of a command already exists as a pattern: `"glass"` and `"ready"` (`interface.py:280-296`).

## 3. Where task 8 can sit: three ways

| way | what it is | what exists for it | what it still needs |
|---|---|---|---|
| A. its own task, fire under it | some of the 8 items of the fire room are cups | the fire room and its agents | a grid version. Fire's board is `gate.py`, which is closed. So either you open it, or a second fire board is written |
| B. its own task, timed clocks under it | some of the 8 items of the timed room are cups | the board and planner of chunk 13, with cups added in this trial | the simulator part: a rules file, slow walking, the word `"slow"` |
| C. a setting of the timed task | `cups` is a number in the timed task's rules, 0 by default | the same as B | the same as B, but no new task id |
| none under it | every item plain, only the 50 seconds of the run | tried on the board as a control | nothing. It is the control that shows a clock is needed |

- B and C are the same rules. They differ only in whether the dataset counts it as task 8 or as a dial of task 3.
- A keeps the same rooms as Liane's seven tasks. B and C keep the same rooms as the timed task.
- I measured B, and "none" as the control. A is not measured: it has no board I may edit.

## 4. The trial on the grid version

`python -m fastenough.design.delicate_grid`, rooms 0 to 49, 3 cups per room drawn from stream 9. A cup in the bag loses a share `spill` of its best value for every tick walked at full speed. Slow walking spills nothing.

### 4.1 Slow walking 2 times slower, every agent (run 12:48 to 12:55)

| clock under it | spill per fast tick | reflex, always fast | reflex, slow with a cup | planner, always fast | planner, always slow | planner, chooses | planner with exact times |
|---|---|---|---|---|---|---|---|
| timed | 0 | 0.562 | 0.529 | 0.879 | 0.826 | 0.881 | 0.960 |
| timed | 0.005 | 0.531 | 0.529 | 0.821 | 0.826 | 0.836 | 0.928 |
| timed | 0.01 | 0.499 | 0.529 | 0.777 | 0.826 | 0.826 | 0.915 |
| timed | 0.02 | 0.441 | 0.529 | 0.712 | 0.826 | 0.832 | 0.908 |
| timed | 0.04 | 0.408 | 0.529 | 0.664 | 0.826 | 0.832 | 0.907 |
| none | 0 | 0.925 | 0.870 | 1.000 | 1.000 | 1.000 | 1.000 |
| none | 0.01 | 0.823 | 0.870 | 0.893 | 1.000 | 1.000 | 1.000 |
| none | 0.04 | 0.669 | 0.870 | 0.740 | 1.000 | 1.000 | 1.000 |

- The planners here see only what an agent is shown, except the last column. Thinking time is not charged.
- A walk of 10 cells is 40 ticks. At spill 0.01 a cup carried fast that far loses 40 % of its best value.
- **With no clock under it, always slow scores 1.000.** There is time for everything. This is the doc's "no pressure by itself", measured.
- **With the timed clocks under it, always slow scores 0.826 and choosing scores 0.826 to 0.836.** The doc's claim does not show at this slow factor.
- The gap from the reflex to the planner is 0.30, but it is the timed task's gap, not the cups'.
- Both reflexes bank after every pick. Under "none" that alone costs them: 8 trips do not fit in 50 seconds.

### 4.2 What each room allows, by slow factor

`python -m fastenough.design.delicate_grid --lean ...`, run 13:08 to 13:22. Timed clocks under it. Every time known, so no forecast is involved: this is what the room allows, not what an agent scores. Rows are saved in `research/fire/results/tasks/delicate_board_trial.txt`.

| cups | slow walking is | spill per fast tick | always fast | always slow | choosing per trip | choosing adds | rooms where it adds over 0.01 |
|---|---|---|---|---|---|---|---|
| 3 | 2 times slower | 0.005 | 0.889 | 0.905 | 0.928 | +0.022 | 19 of 50 |
| 3 | 2 | 0.01 | 0.837 | 0.905 | 0.915 | +0.010 | 17 |
| 3 | 2 | 0.02 | 0.759 | 0.905 | 0.908 | +0.003 | 4 |
| 3 | 3 | 0.005 | 0.889 | 0.877 | 0.918 | +0.029 | 21 |
| 3 | 3 | 0.01 | 0.837 | 0.877 | 0.899 | +0.022 | 22 |
| 3 | 3 | 0.02 | 0.759 | 0.877 | 0.883 | +0.006 | 11 |
| 3 | 4 | 0.005 | 0.889 | 0.845 | 0.909 | +0.020 | 22 |
| 3 | 4 | 0.01 | 0.837 | 0.845 | 0.883 | +0.038 | 22 |
| 3 | 4 | 0.02 | 0.759 | 0.845 | 0.858 | +0.013 | 19 |
| 3 | 6 | 0.005 | 0.889 | 0.782 | 0.898 | +0.009 | 15 |
| 3 | 6 | 0.01 | 0.837 | 0.782 | 0.857 | +0.020 | 19 |
| 3 | 6 | 0.02 | 0.759 | 0.782 | 0.811 | +0.029 | 21 |
| 5 | 3 | 0.005 | 0.847 | 0.823 | 0.891 | +0.044 | 40 |
| 5 | 3 | 0.01 | 0.759 | 0.823 | 0.858 | +0.035 | 32 |
| 5 | 4 | 0.005 | 0.847 | 0.772 | 0.879 | +0.032 | 34 |
| 5 | 4 | 0.01 | 0.759 | 0.772 | 0.836 | +0.065 | 37 |

- "Choosing adds" is choosing minus the better of the two fixed speeds, each held for all 50 rooms.
- **Choosing adds the most where the two fixed speeds tie.** 3 cups: 0.837 against 0.845 gives +0.038. 5 cups: 0.759 against 0.772 gives +0.065. Where one fixed speed is clearly better, choosing adds almost nothing.
- **So the doc's claim holds, but it is small.** At most 0.04 with 3 cups and 0.065 with 5. The gap from the reflex to the planner in the timed task is 0.33.
- More cups make it larger. 8 cups: started 13:23, stopped unfinished, one plan is too slow on the laptop.
- With no clock under it, slow 4, spill 0.01: always fast 0.893, always slow 0.989, choosing 0.996. Choosing adds 0.006.
- The two reflexes at 3 cups, slow 4, spill 0.01: always fast 0.499, slow with a cup 0.462.
- Not run at these settings: the planners that see only what is shown. Only 4.1 has them.

## 5. The same deck for task 8

| slide of the fire deck | the equivalent here | have | missing |
|---|---|---|---|
| The task | the room with the cups marked; rule: fast spills, slow is some times slower | the rule on the board | the choice of clock under it; the picture |
| The same room in the simulator | one picture | nothing | the task in the simulator |
| Three conditions on the grid version | random, the better fixed-speed reflex, planner that chooses the speed | 4.1 at slow 2 | the same at the chosen settings |
| Two checks | thinking time charged; seconds per plan | one plan with cups takes 0.2 to 2 s at 8 items, against 0.1 s without | the charged curve |
| This task's own slide | always fast, always slow, choosing, side by side | 4.2 | your settings |
| Agents without a model | the two reflexes, the three planners | 4.1 at slow 2 | the same at the chosen settings, then the simulator |
| Agents with a model | as Nov 23 | nothing | every run |

## 6. For CR to decide

- **The clock under it:** fire (way A), the timed clocks (B or C), or something else. This decides which rooms it shares.
- **Is task 8 its own task or a dial of the timed task?** B against C.
- **How many cups, how slow, how much spill.** The table in 4.2 is what each choice gives. I have not chosen.
- **Is +0.04 to +0.07 enough for a task of its own?** If not, the spill rule needs to change. Two candidates, not tried: spill that depends on how full the cup is, so a spilled cup can be carried fast; or more than two speeds.
- **Fire's board for way A:** `gate.py` is closed. Open it, or a second board.
- Only after these: the simulator part. PLAN 11.4 lists the files: a rules file, slow walking in `skills.py`, the word `"slow"` in `interface.py`, two fast rules.

## 7. What is on the board now

- `tasks/fire/timed_planner.py`: `Board.cups`, `spill`, `slow`, `speed`; `State.cups`; the word `"slow"` last on a command when a cup is in the bag. With no cups the board is the timed board, and a test holds that.
- `design/delicate_grid.py`: `load` with cups from stream 9, `reflex_slow`, planners held to one speed, `allows`, the sweep.
- `design/test_delicate_grid.py`: 3 tests.
- Decided without CR, to review: stream 9 for the cups; cups drawn from all 8 items whatever their kind; the cup's loss is a share of its best value and stops at nothing; slow walking spills nothing; waiting and picking spill nothing.
