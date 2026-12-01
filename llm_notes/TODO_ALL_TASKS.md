# To-do, every task, scratch to finish

Written Dec 1, 00:33, on CR's ask. Meeting with Tom and Liane: today, Dec 1, 11:00 to 11:30.

**Updated Dec 1, 09:00,** on CR's "cant you do till jev all": the rows down to Jev, for every task. What changed is in section 0.0.

- `[x]` done. `[ ]` not done. `[~]` partly done. `[CR]` waits for a decision of yours.
- Every number is a mean score over rooms 0 to 49 in the simulator unless it says otherwise.
- "As reported" means the Della session told me and I have not seen the rows.
- **My reading of "all 8 tasks":** the 8 tasks that run in the simulator today. That is fire, Liane's six, and the timed task. The delicate object is number 8 on the task list but is not built, so it is section 11.

## 0. What comes next, in order

### 0.0 Done between 05:50 and 09:00, not in the deck

- [x] **Fire's first-option control:** 0.414, against Jev 0.681 and the reflex 0.598. On fire the menu's order does not explain Jev.
- [x] **A grid version for all six of Liane's tasks,** one file, made from her own rule code. Equal to the simulator in 1,200 of 1,200 stored episodes, fire included.
- [x] **A planner for five of the six.** Not the extinguisher.
- [x] **A picture from above of each of the six:** `results/six_tasks_dec01/six_rooms.png`.
- [x] **The third condition with a planner, rooms 0 to 49:** alarm +0.26, wind +0.24, flood +0.27, people +0.34. All four pass. Glass +0.43 on 26 rooms.
- [x] **Thinking time charged, rooms 0 to 49:** at 2 s a decision the planner is at the reflex or below on alarm, wind and flood. People: 42 rooms.
- [x] **One slide in the deck** on what was added to her six tasks, and plain titles on every slide. Deck version 32.
- **Found on the way: walking in water or with a person takes 15 ticks a cell, not the 8 an agent is told (A125).** Liane has not been told.
- [ ] **Waiting on Della:** glass, the average forecast, rooms 50 to 99. The brief is queued; the Della session is offline.
- **Found on the way: the alarm's door holds the robot in the simulator.** Section 4.3. Liane has not been told.
- The laptop was on battery and slept from about 06:40 to 08:50.

### 0.1 Before the meeting at 11:00

- [ ] **You read the five slides I changed last night:** plan, all-agents chart, what the runs say, agents with a model, next. Layout is checked on a local preview only.
- [ ] **You decide what to say about RRARA with Opus.** The slide says "3 rooms only". See 0.3.
- [ ] **You merge and push,** if Tom or Liane should see the code today. The laptop has 15 commits past your push. Della has 2 commits of result files. Section 12.2 has the steps.
- [ ] Nothing else is needed for the deck. The deck argues the timed task end to end.

### 0.2 After the meeting, no decision needed

- [ ] Bring Della's rows to the laptop and check every "as reported" number against them. Section 12.2.
- [ ] Draft the timed task's entry for the task list doc, for you to paste. Section 10.9.
- [x] Read the 16 rooms where the exact-times planner gets full marks, to rule out a trick. Done Dec 1, none found. Section 10.3.

### 0.3 After the meeting, needs your yes

- [CR] **RRARA with Opus on the timed task.** I asked because it costs money, not because I doubt it belongs. Fire has this row, so the timed task should too. It is not needed for today: RRARA with Jev and the 3 Opus rooms both sit at the reflex. 25 rooms cost about 3 dollars, 50 about 6.
- [CR] **Opus on held-out rooms 50 to 99 of the timed task.** About 8 dollars at 0.15 s. Not asked for yet.
- [CR] **Task 8 in the simulator.** Waits on the five choices in section 11.3.
- [CR] **Liane's six tasks held to the fire steps.** Waits on whether you want both methods on every task. Section 12.1.

## 1. The steps every task goes through

This is the fire order and the Nov 23 deck. Sections 3 to 11 use these letters.

- **A. The task on paper**
  - A1 rules on one page
  - A2 a picture from above
  - A3 a picture of the same room in the simulator
- **B. Grid version**
  - B1 a board that plays with no simulator
  - B2 every setting tried written in a table, then frozen
  - B3 the board gives the simulator's score, room by room
- **C. Three conditions, 50 rooms, 95 % intervals**
  - C1 random at most 0.25
  - C2 reflex not near the top
  - C3 a planner that sees only what an agent sees, time not charged, at least 0.15 above the reflex
  - C4 a reference that knows the future, beside it
  - C5 the same in the simulator
- **D. Two checks before any model**
  - D1 thinking time charged, 0 to 10 s
  - D2 seconds for one real plan, by number of items
- **E. Agents without a model**
  - E1 fast rules beside the reflex
  - E2 Liane's fair oracle as a second method
- **F. Agents with a model.** Each needs your yes, 3 rooms first, and the cost.
  - F1 Jev before every command
  - F2 first option on the list, no model, as a control
  - F3 Opus charged 0.15 s a call
  - F4 Opus charged its real time
  - F5 RRARA version 1 with Jev
  - F6 RRARA version 1 with Opus
- **G. Thinking before the run.** Liane's method.
  - G1 a program written from recorded games
  - G2 trained on rooms 100 to 109, checked on 110 to 119
- **H. Held-out rooms 50 to 99**
- **I. Showing it**
  - I1 one chart of every agent on the same rooms
  - I2 what the runs say, failed runs kept
  - I3 slides
- **J. Records**
  - J1 choices in `ASSUMPTIONS.md` with a number
  - J2 an entry in the task list doc
  - J3 tests pass
  - J4 pushed

## 2. All eight at a glance

| step | fire | alarm | glass | wind | flood | people | extinguisher | timed |
|---|---|---|---|---|---|---|---|---|
| A rules, pictures | done | from above | from above | from above | from above | from above | from above | done |
| B grid version | done | done | done | done | done | done | done | done |
| C3 planner gap | +0.22 | +0.26 | +0.43, 26 rooms | +0.24 | +0.27 | +0.34 | no planner | +0.33 |
| E2 fair oracle gap | +0.22 | +0.16 | +0.30 | **+0.14** | +0.20 | +0.20 | +0.26 | +0.26 |
| D two checks | done | done | no | done | done | 42 rooms | no | done |
| F1 Jev | 0.68 | 0.53 | 0.59 | 0.58 | 0.56 | 0.38 | 0.70 | 0.65 |
| F2 control | 0.41 | 0.12 | 0.31 | 0.29 | 0.31 | 0.00 | 0.41 | 0.64 |
| F3 Opus 0.15 s | 0.86 | 15 rooms | 7 rooms | no | no | no | no | 0.81 |
| F4 Opus real time | 0.38 | no | no | no | no | no | no | 0.49 |
| F5 RRARA Jev | 0.58 | no | no | no | no | no | no | 0.55 |
| F6 RRARA Opus | 0.63 | no | no | no | no | no | no | 3 rooms |
| G written program | 0.69 | yes | yes | yes | yes | yes | yes | no |
| H held-out rooms | done | done | done | done | done | done | done | no Opus |
| I chart, slides | done | tables | tables | tables | tables | tables | tables | done |

- The fire and timed rows are yours. The six middle columns are Liane's tasks, read from her files.
- The timed task's Opus numbers and its fair oracle are as reported.
- The planner gaps of the six are for the careful planner on the grid version, rooms 0 to 49, against the reflex. "From above" means a picture from the grid version; no picture from the simulator.

## 3. Fire. Task 1 on the list. Yours.

### 3.1 Done

- [x] A to E, all steps. Random 0.04, reflex 0.60, planner 0.82, careful planner 0.94. Grid version: 0.60 and 0.85.
- [x] D1: 2 s a plan scores 0.34, below the reflex. D2: one plan takes 1 to 2 s at 8 items.
- [x] F1 Jev 0.68. F3 Opus 0.86. F4 Opus at its real time 0.38. F5 0.58. F6 0.63.
- [x] G: the program Opus wrote scores 0.685.
- [x] H: 50 new rooms. Reflex 0.63, planner 0.89, careful planner 0.93.
- [x] I and J: the Nov 23 deck, the entry in the task list doc.

### 3.2 Not done

- [x] F2, the first-option control. Run Dec 1: 0.414, -0.184 against the reflex; it dies in 28 of 50 rooms. Jev minus it: +0.267, +0.166 to +0.374.
- [ ] No person has played.
- [ ] Run-to-run noise is not measured. Each agent ran once per room.
- [ ] A program may redraw the future: it can import `numpy`, and every random stream is seeded by the room number. Found Nov 29. The 33 stored programs do not do it. Not closed.
- [ ] In the simulator the robot slides without turning, and a pick is a 1 s wait with no arm.

### 3.3 Your decisions

- [CR] Is the number of items enough of a setting, or does the task need something a program cannot plan exactly? This is the open concern in the task list doc.

## 4. Alarm. Task 4 on the list. Liane's.

### 4.1 Done, from her files

- [x] A1 rules. B2 settings table. C1 random 0.05. C2 reflex 0.50.
- [x] E1 fast rules, with batching. E2 fair oracle 0.665, gap +0.163, interval +0.082 to +0.238.
- [x] G written programs: 0.581 from Haiku's games, 0.592 from the planner's.
- [x] H: test rooms 0 to 99.
- [x] F1 Jev 0.528, level with the reflex. F2 control 0.123. Laptop, Nov 30.
- [~] F3 Opus, rooms 0 to 14 only: 0.640.

### 4.2 Against the fire steps

- [x] A2 picture from above. [ ] A3 picture from the simulator.
- [x] B1 grid version, B3: 150 of 150 stored episodes equal, with the door's hold.
- [~] C3 planner, rooms 0 to 24: 0.767 with the door assumed early, gap +0.307, +0.224 to +0.396. Her fair oracle on those rooms: 0.617.
- [ ] C4 the planner that knows the future: playing. Rooms 25 to 49. C5 in the simulator.
- [ ] D1 thinking time charged: playing. D2: one plan is 2 to 3 s on battery.
- [ ] F3 on all 50 rooms. F4, F5, F6.
- [ ] I1 chart. J1 choices in the assumptions log.

### 4.3 Flags

- **The door holds the robot (A124).** In the simulator the door shuts on the back half of a robot walking out of the doorway, and the robot cannot move again. Seen in kinder on room 36: the reflex ends on 0.27, and on 0.83 without the hold. It caught the stored reflex in rooms 8, 21, 23 and 36 of 0 to 49. Every stored alarm number has it in. I read it as a fault, not a rule. Nothing of hers was changed.
- [CR] Tell Liane about the door, or not.
- **The planner needs the door assumed early.** Assumed in the middle of the ticks still possible, it loses its whole bag in 6 of 25 rooms.
- With her fair oracle the interval of the gap goes under 0.15. With the planner it does not, on 25 rooms.
- Liane says herself it is the weakest task and should bite harder. That is on her own not-done list.

## 5. Glass. Task 10 on the list. Liane's.

### 5.1 Done, from her files

- [x] A1, B2. C1 random 0.14. C2 reflex 0.46.
- [x] E2 fair oracle 0.756, gap +0.297.
- [x] G programs: 0.643 and 0.733.
- [x] H.
- [x] F1 Jev 0.586, ahead of the reflex by 0.128. F2 control 0.310.
- [~] F3 Opus, rooms 0 to 6 only: 0.620. Her spending cap was reached.

### 5.2 Against the fire steps

- [x] A2 from above. B1, B3: 200 of 200 stored episodes equal.
- [ ] C3, C4: the planner is playing rooms 0 to 24. A3. D1, D2.
- [ ] F3 on 50 rooms. Her own list has rooms 7 to 14, about 6 dollars.
- [ ] F4, F5, F6. I1. J1.

### 5.3 Flags

- A written program scores 0.73 and the fair oracle 0.74. So almost nothing is left for thinking during the run, by her method.

## 6. Wind. Part of task 2 on the list. Liane's.

### 6.1 Done, from her files

- [x] A1, B2. C1 random 0.02. C2 reflex 0.51.
- [x] E2 fair oracle 0.643. G programs: 0.615 and 0.656. H.
- [x] F1 Jev 0.583, ahead of the reflex by 0.078. F2 control 0.292.

### 6.2 Against the fire steps

- [x] A2 from above. B1, B3: 150 of 150 stored episodes equal.
- [~] C3 careful planner, rooms 0 to 24: 0.677, gap +0.237, +0.092 to +0.366. Her fair oracle there: 0.595.
- [~] D1, 19 rooms: 0.66 not charged, 0.48 at 1 s a decision, 0.30 at 2 s, 0.06 at 5 s. Reflex 0.44.
- [ ] C4 playing. Rooms 25 to 49. A3. C5.
- [ ] F3, F4, F5, F6: no Opus run at all. I1. J1.

### 6.3 Flags

- **With her fair oracle the gap is +0.138, under the 0.15 line.** With the careful planner it is +0.24 on rooms 0 to 24, but the interval starts at +0.09. 25 rooms do not settle it.
- The planner with the average forecast scores 0.46, level with the reflex: it dies or loses its bag in 11 of 25 rooms. Embers and the turn are not in the forecast.
- A program from the planner's games scores above the fair oracle.

## 7. Flood. Part of task 2 on the list. Liane's.

### 7.1 Done, from her files

- [x] A1, B2. C1 random 0.02. C2 reflex 0.53.
- [x] E2 fair oracle 0.723, gap +0.197. G programs: 0.583 and 0.635. H.
- [x] F1 Jev 0.561, level with the reflex. F2 control 0.308.

### 7.2 Against the fire steps

- [x] A2 from above. B1, B3: 150 of 150 stored episodes equal.
- [~] C3 careful planner, rooms 0 to 24: 0.776, gap +0.246, +0.147 to +0.329. Her fair oracle there: 0.698.
- [~] D1, 13 rooms: 0.76 not charged, 0.40 at 1 s a decision, 0.29 at 2 s, 0.19 at 5 s. Reflex 0.52.
- [ ] C4 playing. Rooms 25 to 49. A3. C5.
- [ ] F3, F4, F5, F6. I1. J1.

## 8. People. A person to bring out. Liane's.

It is not task 5 on the list, people walking through the room. It is closest to task 7. My reading.

### 8.1 Done, from her files

- [x] A1, B2. C1 random 0.02. C2 reflex 0.34.
- [x] E2 fair oracle 0.543, gap +0.203, interval +0.129 to +0.272.
- [x] G programs: 0.585 and 0.509. H.
- [x] F1 Jev 0.382, level with the reflex. F2 control 0.000.

### 8.2 Against the fire steps

- [x] A2 from above. B1, B3: 150 of 150 stored episodes equal.
- [~] C3 careful planner, rooms 0 to 24: 0.677, gap +0.361, +0.264 to +0.462. Her fair oracle there: 0.507.
- [ ] D1 playing. C4 playing. Rooms 25 to 49. A3. C5.
- [ ] F3, F4, F5, F6. I1. J1.

### 8.3 Flags

- **A written program, 0.585, is above the fair oracle, 0.543.** So the fair oracle is not an upper reference here.
- **The careful planner, 0.677 on rooms 0 to 24, is above both.** So the third condition now has a number: +0.36. The program's 0.585 is on rooms 0 to 49, so the two are not on the same rooms yet.
- The interval of the gap goes under 0.15.

## 9. Extinguisher. Part of task 2 on the list. Liane's.

### 9.1 Done, from her files

- [x] A1, B2. C1 random 0.04. C2 reflex 0.60.
- [x] E2 fair oracle 0.857, gap +0.260. G programs: 0.702 and 0.724. H.
- [x] F1 Jev 0.697, ahead of the reflex by 0.099. F2 control 0.414.

### 9.2 Against the fire steps

- [x] A2 from above. B1, B3: 200 of 200 stored episodes equal.
- [ ] C3, C4: no planner. A spray changes the fire, so the planner's tables do not exist. It needs a search that plays the room forward. Not written.
- [ ] A3. D1, D2.
- [ ] F3, F4, F5, F6. I1. J1.

### 9.3 Flags

- Its setting was changed once after strong agents found a trick: one spray at the start ended the fire. The old results are kept.

## 10. Timed. Task 3 on the list, objects that spoil. Yours.

### 10.1 A, the task on paper

- [x] A1 rules, `TASKS.md` section 11. A2 picture. A3 simulator picture.
- [x] The task's own slide: what an item is worth over time.

### 10.2 B, grid version

- [x] B1 board and search, `tasks/fire/timed_planner.py`, `design/timed_grid.py`. Rooms 0 to 99 saved.
- [x] B2 nine settings in a table, on both room sets. All nine pass.
- [x] B3 board equals simulator in 50 of 50 rooms, for the reflex, three planners and four reflex-while-planning variants.
- [CR] Does any setting change, or are the starting settings frozen?

### 10.3 C, three conditions

- [x] C1 random 0.003. C2 reflex 0.562.
- [x] C3 planner on what is shown 0.890, gap +0.328, interval +0.282 to +0.378.
- [x] C4 planner with exact times 0.959. Not knowing costs 0.07.
- [x] C5 the same in the simulator.
- [x] The same planner with one item per trip: 0.728. Half of the gap is the bag.
- [x] The exact-times planner has full marks in 16 of 50 rooms. Read for a trick on Dec 1: none found. Each plan fetches all 8 items in 1 to 3 trips home and ends between tick 204 and 469. No single command wins a room. What makes full marks possible is the bag, which holds up to 8.
- [CR] The third bar. The deck uses the planner on what is shown with any bag.

### 10.4 D, two checks

- [x] D1 four ways to use a slow plan, 0 to 10 s. Standing to think crosses the reflex between 2 and 3 s.
- [x] D2 one plan: 0.1 s at 8 items, 3 s at 12, 17 s at 14.
- [ ] More than 8 items is timed only. No room with more items has been played.
- [CR] Should one long thought at the start cost something? Now planning once scores about 0.80 up to 5 s.

### 10.5 E, agents without a model

- [x] E1 reflex that waits 0.626, and four more rules.
- [x] E2 Liane's fair oracle 0.82, as reported. Gap to the reflex +0.26.

### 10.6 F, agents with a model

- [x] F1 Jev 0.650. F2 control 0.641. Jev is level with the control.
- [x] F3 Opus at 0.15 s: 0.805, as reported. 8.04 dollars.
- [x] F4 Opus at its real time: 0.491, as reported. Below the reflex by 0.07. 4.63 dollars.
- [x] F5 RRARA with Jev: 0.554 with the checker's time free, 0.556 with it counted.
- [~] F6 RRARA with Opus: 3 rooms only, 0.485, as reported.
- [CR] The menu is sorted by value, so option A is itself a rule here. Keep the order, or shuffle it?
- [CR] Should an agent stop when only "wait" is on the menu?
- [CR] The model's text still has sentences about fire. Keep or cut?

### 10.7 G, thinking before the run

- [ ] G1 no program has been written for the timed task.
- [CR] It needs new text in `PROGRAM_API.md`. That file is a condition, so the text is yours to approve.

### 10.8 H, held-out rooms 50 to 99

- [x] Agents without a model: random 0.005, reflex 0.619, planner 0.905, gap +0.286.
- [x] Jev 0.658. Control 0.627. RRARA with Jev 0.619.
- [x] The settings table. Della's copy equals the laptop's.
- [ ] Opus on these rooms: not run.
- The reflex that waits does not clearly carry over: +0.029 there.

### 10.9 I and J, showing it and records

- [x] I1 chart of twelve agents. I2 what the runs say. I3 deck of 14 slides.
- [x] J1 A107 to A122. J3 17 tests of the timed agents pass on the laptop; 285 tests of the branch on Della, as reported.
- [ ] J2 the task list doc has no entry for the timed task. I will draft it. Pasting it is yours.
- [ ] J4 15 laptop commits and 2 Della commits are not pushed.
- [CR] Checklist item 6, and the interface version. It stays "3" so Liane's test and `PROGRAM_API.md` hold. A109.

## 11. Delicate object in hand. Task 8 on the list. Yours. Not built.

### 11.1 Done

- [x] A plan, step for step with the fire slides: `SLIDES_PLAN_DELICATE.md`.
- [x] B1 cups on the timed board: `Board.cups`, spill, slow walking, the word `"slow"`. `design/delicate_grid.py`, 3 tests.
- [x] A first table of settings on the board: 3, 5 and 8 cups, slow factor 2 to 6, spill 0.005 to 0.04.
- [x] The control with no clock under it: always slow scores about 1.0. The doc's "no pressure by itself", measured.

### 11.2 What the board says so far

- Choosing the speed per trip adds at most 0.04 with 3 cups, 0.065 with 5, 0.04 to 0.08 with 8.
- The gap from reflex to planner is about 0.30, but it is the timed task's gap, not the cups'.

### 11.3 Your decisions, before anything is built

- [CR] The clock under it: fire, the timed clocks, or something else.
- [CR] Its own task, or a dial of the timed task.
- [CR] How many cups, how slow, how much spill.
- [CR] Is +0.04 to +0.08 enough? If not, the spill rule changes. Two candidates, not tried: spill that depends on how full the cup is; more than two speeds.
- [CR] For fire under it: `gate.py` is closed. Open it, or write a second fire board.

### 11.4 Not done, in order, after 11.3

- [ ] A1 rules on one page. A2, A3 pictures.
- [ ] B2 the settings table at the chosen settings, then frozen.
- [ ] C1 to C4 on the board at the chosen settings. The planners that see only what is shown ran at slow factor 2 only.
- [ ] The simulator part: a rules file, slow walking in `skills.py`, the word `"slow"` in `interface.py`, two fast rules.
- [ ] B3, C5 in the simulator.
- [ ] D1 the charged curve. D2 is measured: 0.2 to 2 s a plan with cups at 8 items.
- [ ] E, F, G, H, I, J: all of it.

## 12. Across tasks

### 12.1 The method, not a task

- [ ] **RRARA with a command that can be cut short.** On the board, the reflex acting while a plan is made scores 0.73 at 2 s if its walk can be cut, and 0.66 if not. RRARA version 1 never cuts. This is Tom's fast-and-slow idea, and it is not built with a model.
- [ ] What is left for thinking during the run, per task: the best agent that looks again minus the best that thinks only before. By Liane's method it is 0.01 to 0.05 on five tasks.
- [~] Your method on Liane's six: started Dec 1 on your word. One grid version and one planner cover five of them. Left: glass, rooms 25 to 49, the reference, the simulator, the extinguisher's planner, the charts.
- [CR] Her method on the timed task: a written program. Not started.
- [CR] If yes, which task first. Wind and the alarm are the two whose third condition is in doubt.

### 12.2 Housekeeping

- [ ] Merge and push. Order: you push the laptop's branch; Della pulls it and merges its 2 commits; Della's branch is pushed by you from there; the laptop pulls. I hand you each command. I do not push.
- [ ] After that, I read Della's rows and check every "as reported" number.
- [ ] Your word on two readings of mine: A121, that "run as much as possible" covered the 8-dollar Opus run; A122, that your words reached Della against your Nov 23 "start nothing" instruction there.
- [ ] The laptop's Anthropic key file is refused by the API. Opus runs only on Della until you replace it.

### 12.3 Money so far

- Nov 30: Della 13.81 dollars, laptop 0.77. Together 14.58.
- Dec 1: nothing.

## 13. Ideas on the task list that are not built

- [ ] 5 people walking through the room.
- [ ] 6 an object about to fall off a counter.
- [ ] 7 a person waiting. Liane's people task is near it.
- [ ] 9 a slippery patch. 11 a complicated path with a deadline.
- [ ] 12 part of the room hidden. 13 no second try. 14 a fixed number of model calls.
- [ ] Of task 2: two ways out. Of task 4: a closing door, if her alarm does not cover it. Not checked.
