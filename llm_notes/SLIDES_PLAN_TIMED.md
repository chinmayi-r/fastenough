# Plan: the slides for Tom on the timed task, step for step with the fire slides

Written Nov 30, 06:25, on CR's ask: look at the Nov 23 slides and the meeting notes, reflect on every step and why it was done, and plan the same for this task.

## 1. In short

- The fire deck made one argument in a fixed order: here is the task, it passes the three conditions, thinking time matters on it, here is every agent on the same 50 rooms.
- For the timed task we have the task and two of the nine bars. We do not have the third condition, which is the heart of the deck.
- I built things in the wrong order. Fire's rules were chosen on a grid version first and only then built in the simulator. Here the simulator came first and the grid version came last.
- Nothing built is thrown away. Each piece lands on a slide, except three lines for Liane's oracle.
- The work left, in fire's order: grid version, planner, the three conditions, the two checks, pictures. Then language models, which need your yes and a cost.

## 2. What the fire deck did, and why

Sources: `Update Mon Nov 23 (slides).pdf`; Granola summaries of Nov 17, Nov 23 and Nov 25. I read the summaries, not the transcripts.

| slide | what it showed | why we did it |
|---|---|---|
| The fire task | one picture from above, six rules, the score | a reader gets the task in a minute |
| The same room in the simulator | one picture | the grid is the lab room, not a toy |
| Three conditions on the grid version | random 0.04, reflex 0.60, planner 0.85; in the simulator 0.04, 0.60, 0.82 | the gate agreed on Nov 17: random bad, reflex not good, unlimited thinking clearly above the reflex |
| Two checks before a language model | a planner charged 2 s per plan scores 0.34, below the reflex; one plan takes 1 to 2 s at 8 items | to show the task punishes slow thinking, and is not too easy to plan, before spending on models |
| Agents without a model, with a model, all on one chart | nine agents on the same 50 rooms | one comparison under one set of rules |
| What the runs say; Liane's method; useless runs kept | the gap to close is 0.60 to 0.86 | Nov 17: "present all experiments tried, even failed ones" |

- The rules were chosen on the grid version, because it runs in seconds, and then checked in the simulator.
- The planner on the slide "sees only the current fire". It does not know the future. Its thinking time is not charged.
- Tom on Nov 23: results between random and the planner are expected, and many dials are free. He proposed anytime planning as the frame, and more environments in parallel.
- Liane on Nov 25: set a task with one baseline, freeze it, then compare. Decide which property of the task goes on the axis.

## 3. The same deck for the timed task

| slide | the equivalent here | have | missing |
|---|---|---|---|
| The timed task | the room from above with items coloured by kind; a small plot of one item's value over time with its shown range; six rules | the rules, in `TASKS.md` section 11 | the picture and the plot |
| The same room in the simulator | one picture | the room runs | the picture |
| Three conditions on the grid version | random, reflex, planner that sees only the ranges, on 50 boards; then the same in the simulator | simulator: random 0.003, reflex 0.562 | the grid version of random and reflex; the planner, both places |
| Two checks | the planner charged 0 to 10 s per plan while the clocks run; seconds per plan at 8 items | nothing | both, on the grid, cheap once the planner exists |
| Agents without a model | random, reflex, planner with ranges, planner with exact times, the rule that waits | reflex that waits 0.626, four more rules | the two planner rows |
| Agents with a model | Jev and Opus before every command, RRARA version 1 | the observation, the text, the command `"ready"` | every run; cost; your yes |

- **This task's own slide, which fire could not have:** the same rooms with exact times and with ranges. The difference is what not knowing costs. The dial is how uncertain the clocks are, $\sigma$. That is a candidate for Liane's "property on the axis".
- **Tom's anytime frame fits the first check.** Score against thinking time charged is an anytime curve for this task. My reading, not his words.
- **Planner with exact times** is the parallel of the fire bound that knew the future fire. It is a reference, not the third condition.

## 4. What I built since Nov 29, and where each piece lands

| built | what it is in fire's steps | on the path |
|---|---|---|
| 12a the clock, 12b the kinds in the room | "decide the rules" and "build the task in the simulator" | yes, but the settings are untried starting values |
| 12c what an agent sees, the text, `"ready"` | fire's interface chunk, needed for the model slide | yes, early |
| 12d five fast rules | extra rows beside the reflex | yes, as rows |
| 12d a clock's future drawn again | how the planner with ranges imagines futures | yes |
| 12d the branch in Liane's oracle | her method | no. Three lines, left in, unused. The probe is stopped |
| 50 rooms with random, reflex and five rules | two of the three conditions, in the simulator | yes |
| 13a the board and the exhaustive search | the grid version and the planner | yes |

## 5. Order of work from here

1. **The grid version.** Save the board of rooms 0 to 49 once, so the board runs with no simulator. Random and reflex on the board. Check them against the simulator's 0.003 and 0.562.
2. **Planner with exact times** on the 50 boards. Seconds per plan measured.
3. **Planner with ranges** on the 50 boards: $K$ drawn futures, best mean, one command, look again.
4. **The three conditions.** If they fail, change the settings on the board, write down every value tried, freeze.
5. **The planners in the simulator**, 50 rooms. The board's score must equal the simulator's.
6. **The two checks** on the board.
7. **Pictures**, then the deck with the builder of Nov 23.
8. **Language models:** only on your yes, 3 rooms first, cost in dollars.

- Steps 1 to 3 need no simulator run beyond 50 resets. Step 5 is a laptop run of tens of minutes.
- Time, honestly. The meeting is Tuesday Dec 1. Steps 1 to 7 fit in a day if a plan takes seconds, not minutes. Not measured yet.
- Task 8 comes after. Its plan is still PLAN 11.3.

## 6. For CR to decide

- Is "planner that sees only the ranges, thinking time not charged" the right third bar, as "sees only the current fire" was?
- If the conditions fail, may I change the lengths, the mix and $\sigma$ on the board, as fire's rules were searched?
- Model runs for this deck: yes or no, and the budget.
- Neither planner searches "stand for part of a rise, then pick". Leave it out, or add it?

## 7. Where it stands (Nov 30, 06:33)

- Steps 1 to 3 of section 5 are done on the grid version. Steps 4 to 8 are not started.
- The board is the simulator for the reflex: 50 of 50 rooms equal.

| bar for the three-conditions slide | mean, 50 rooms | where |
|---|---|---|
| random | 0.003 | simulator |
| reflex | 0.562 | board and simulator |
| planner that sees only the ranges | 0.917 | board |
| planner that knows every end time | 0.959 | board |

- Fire's slide had 0.04, 0.60 and 0.85 on its grid version.
- Not knowing the exact times costs 0.042 at these settings. That is small. If the task's own slide is to show a real cost, the uncertainty has to go up, and that is a change of settings.

## 8. CR's worry: is 0.9 too easy, is the reflex too weak, does the planner see too much (Nov 30, 06:40)

All on the grid version, rooms 0 to 49, starting settings. `python -m fastenough.design.timed_grid --agents ... [--charge N]`.

| agent | what it may use | mean | full marks in |
|---|---|---|---|
| reflex | fire's rule, unchanged | 0.562 | 0 rooms |
| rule: wait for the rise, soonest pick first, bank after every pick | what is shown | 0.582 | 0 |
| rule: the same, bag of 3 | what is shown | 0.581 | 0 |
| planner, bank after every pick | what is shown | 0.727 | 0 |
| planner, bank after every pick | exact times | 0.824 | 0 |
| planner, low end of every range | what is shown | 0.895 | 1 |
| planner, middle of every range | what is shown | 0.890 | 4 |
| planner, 8 drawn futures | the present speed of each clock, exactly | 0.917 | 6 |
| planner | exact times | 0.959 | 16 |

- "What is shown" is the observation's key `clock` and nothing else: the phase, the share done to 0.01, the ranges in whole ticks. One forecast is made from it, as fire's planner made one forecast of the fire.
- Thinking time charged before every command, planner on what is shown: 0 s 0.890, 0.5 s 0.825, 1 s 0.759, 2 s 0.619, 3 s 0.448, 5 s 0.271, 10 s 0.024. The reflex is 0.562. Fire's planner at 2 s scored 0.34 against a reflex of 0.60.

## 9. Steps 5 to 7 done (Nov 30, 12:45)

- **Step 5, the planners in the simulator:** done. The board's score equals the simulator's in 50 of 50 rooms for the planner on what is shown and for the planner with exact times, and in 50 of 50 for the one that banks after every pick.
- **Step 6, the two checks:** done on the board. Numbers in DESIGN.md, chunk 14.
- **Step 7, pictures and deck:** done. 12 slides, same builder and look as Nov 23. Files in `G:/iw-thinking-fast/results/slides_dec01`.
- **Step 4, CR's choice of third bar:** not made. The deck uses the planner on what is shown with any bag, 0.890. The other chart is saved beside it.
- **Step 8, language models:** not started. Needs her yes, 3 rooms first, and the cost.

| slide of the Nov 23 deck | slide of this deck | state |
|---|---|---|
| What I planned | What I planned | written |
| The fire task | The timed task | picture and six rules |
| none | What an item is worth over time | this task's own slide |
| The same room in the simulator | the same | picture |
| Three conditions | the same | 0.00, 0.56, 0.89; simulator the same |
| Two checks | the same | both measured |
| Agents without a model | the same | six rows |
| Agents with a model | the same | every row "not run" |
| Every agent on one chart | the same | agents without a model only |
| What the runs say | the same | seven lines |
| Next week | Next | candidates only, for CR to edit |

- **The result fire did not have:** one long thought at the start is almost free here. Planning once scores 0.80 to 0.85 with 0 to 5 s charged. If the task should punish that too, something has to be running out from the first tick. That is a change of settings and is CR's call.
