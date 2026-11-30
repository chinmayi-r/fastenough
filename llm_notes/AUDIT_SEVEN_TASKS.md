# Liane's seven tasks against the fire steps

Written Nov 30, 14:37, on CR's ask: go through everything Liane did, hold each task to the same checklist as the timed task, say what differs and what is worth borrowing. Read-only. Nothing of hers was changed or run.

## 1. In short

- **Her tasks were built to answer a different question.** Hers: does the new hazard cost the reflex, and can a one-line rule get it back? The fire steps ask: does the task pass the three conditions, and does thinking time matter on it?
- **Against the fire steps, the same four things are missing on all six new tasks:** a grid version, a planner, any run with thinking time charged, and a picture.
- **The third condition was first shown with an oracle that knows the future** (her section 7). That is not an agent. Her later fair oracle (section 10) does not know the future. With it, wind is under the 0.15 line and the alarm is just over it.
- **Model agents ran on two of the six, on few rooms:** Opus on the alarm, 15 rooms, and on the glass, 7 rooms. No Jev, no RRARA, no Opus at its real time. Nothing on wind, flood, people, extinguisher.
- **Three things she did that the fire work did not:** rooms held out for testing, a fair oracle that needs no board, and every setting tried written in a table.

## 2. Sources

- Her write-up: `fastenough/research/fire/TASKS.md` sections 1 to 10.
- Her rows: `fastenough/research/fire/results/tasks/` (`all_tasks_rooms_0`, `oracle`, `oracle_fair`, `compiled_*`). I worked the numbers in section 4 out again from these files. They match her tables.
- Her code: `research/fire/oracle.py`, `research/fire/run_tasks.py`, `tasks/fire/interface.py:105-126`.
- The gate: random at most 0.25; unlimited-time agent minus reflex at least 0.15; reflex not near the top (CR, Nov 17 and Nov 23).

## 3. The checklist, task by task

"Yes" means I found it in her files. The fire and timed columns are for comparison.

| step of the fire work | fire | timed | alarm | glass | wind | flood | people | extinguisher |
|---|---|---|---|---|---|---|---|---|
| rules written on one page | yes | yes | yes | yes | yes | yes | yes | yes |
| a picture of the task | yes | yes | no | no | no | no | no | no |
| a grid version, no simulator | yes | yes | no | no | no | no | no | no |
| settings tried in a table, then frozen | yes | first settings, none tried | yes | yes | yes | yes | yes | yes, changed once after strong agents were seen |
| random at most 0.25 | 0.04 | 0.003 | 0.05 | 0.14 | 0.02 | 0.02 | 0.02 | 0.04 |
| reflex not near the top | 0.60 | 0.56 | 0.50 | 0.46 | 0.51 | 0.53 | 0.34 | 0.60 |
| a planner that sees only what an agent sees | yes | yes | no, fair oracle | no, fair oracle | no, fair oracle | no, fair oracle | no, fair oracle | no, fair oracle |
| its gap to the reflex at least 0.15 | +0.22 | +0.33 | +0.16 | +0.30 | **+0.14** | +0.20 | +0.20 | +0.26 |
| the same in the simulator | yes | yes | simulator only | simulator only | simulator only | simulator only | simulator only | simulator only |
| check 1: thinking time charged | yes | yes | no | no | no | no | no | no |
| check 2: seconds per plan | yes | yes | run time only | run time only | run time only | run time only | run time only | run time only |
| agents without a model, same 50 rooms | yes | yes | yes | yes | yes | yes | yes | yes |
| Jev before every command | yes | yes | no | no | no | no | no | no |
| Opus, 0.15 s charged | yes | no | 15 rooms | 7 rooms | no | no | no | no |
| Opus, real time charged | yes | no | no | no | no | no | no | no |
| RRARA version 1 | yes | no | no | no | no | no | no | no |
| one chart of every agent | yes | yes | tables | tables | tables | tables | tables | tables |
| failed runs kept | yes | yes | yes | yes | yes | yes | yes | yes |
| rooms held out for testing | partly | no | yes | yes | yes | yes | yes | yes |
| choices in the assumptions log | yes | yes | no | no | no | no | no | no |
| the fire task still gives the same rows | | yes | yes | yes | yes | yes | yes | yes |

## 4. The third condition, from her rows

Rooms 0 to 49, clock off. Gap is to the plain reflex, paired by room, bootstrap 95 % interval.

| task | random | reflex | fair oracle | gap | oracle that knows the future | gap | fair oracle, seconds a room |
|---|---|---|---|---|---|---|---|
| fire | 0.041 | 0.598 | 0.820 | +0.222, +0.180 to +0.266 | 0.826 | +0.228 | 533 |
| alarm | 0.046 | 0.501 | 0.665 | +0.163, +0.082 to +0.238 | 0.808 | +0.307 | 2,226 |
| glass | 0.141 | 0.458 | 0.756 | +0.297, +0.210 to +0.382 | 0.810 | +0.351 | 3,636 |
| wind | 0.019 | 0.505 | 0.643 | **+0.138**, +0.065 to +0.205 | 0.731 | +0.226 | 712 |
| flood | 0.015 | 0.526 | 0.723 | +0.197, +0.155 to +0.241 | 0.762 | +0.236 | 1,700 |
| people | 0.019 | 0.339 | 0.543 | +0.203, +0.129 to +0.272 | 0.614 | +0.274 | 4,230 |
| extinguisher | 0.041 | 0.598 | 0.857 | +0.260, +0.207 to +0.313 | 0.905 | +0.307 | 2,118 |

- **Wind does not reach 0.15 with an agent that cannot see the future.** With the oracle that can, it does.
- **Alarm and people reach it on the mean, but the interval goes under 0.15.**
- **People:** a written program scores 0.585 on these rooms, above the fair oracle's 0.543. So the fair oracle is not an upper reference there.
- **Against her best fast rule with batching, rooms 0 to 99, from her table:** fire +0.16, alarm +0.05, glass +0.11, wind +0.13, flood +0.17, people +0.08, extinguisher +0.19. The gate is defined against the reflex, so this is beside the gate, but it is what a cheap rule already gets.
- She says herself that the alarm is the weakest task and needs to bite harder (her section 7 and 9).

## 5. What differs between her way and the fire way

| | the fire way | her way |
|---|---|---|
| the question | three conditions, then thinking time | how much the hazard costs the reflex, and whether a one-line rule recovers it |
| where settings are tried | a grid version, seconds per 50 rooms | the simulator on a cluster, thousands of rows |
| the strong reference | a search over every order of commands on a board | an oracle: replay the simulator, try each command once, let a fast rule finish |
| what it knows | only what an agent sees | first version: the true future. Fair version: 4 drawn futures |
| what it costs | 0.1 s a plan at 8 items | 9 to 70 minutes a room |
| how strong | the best play on its forecast | a lower bound: one command ahead, then a rule |
| thinking time | charged from 0 to 10 s | never charged |
| the method tested | agents that think during the run | a program written before the run |
| rooms | 0 to 49 | train 100 to 109, validate 110 to 119, test 0 to 99 |
| fast rules | the reflex and a few orders | one variant per hazard, and a batching wrapper on each |
| where choices are recorded | ASSUMPTIONS.md with a number | TASKS.md |

- Her oracle needs no model of the task, so every new task gets it with no new code. That is its strength. A board has to be written per task.
- Her oracle cannot be charged thinking time in any useful way: it takes minutes to hours per room.

## 6. Ideas of hers that could be borrowed

Not picked. Each with what it would give and what it costs.

| idea | what it would give for the timed task | cost |
|---|---|---|
| rooms held out for testing | the fast rules were written looking at room 0, and the deck's numbers are all rooms 0 to 49. Rooms 50 to 99 would show whether they carry over | 50 more rooms saved from the simulator, then seconds on the board |
| a table of every setting tried | a row per $\sigma$, hold length and mix, with reflex and planner. This is the "property on the axis" from Nov 25 | minutes on the board per row |
| the batching wrapper `+batch` | whether "pick up what is within 3 cells before going home" helps the timed rules. My own bag-of-3 rule did not help: 0.581 against 0.582 | 5 minutes in the simulator |
| the fair oracle as a second opinion | an independent check of the board planner's 0.89 by a method that shares no code with it. The timed branch is already written | 20 to 30 minutes a room, so Della |
| oracle minus fair oracle | what knowing the future is worth. We have this already: 0.96 against 0.89 | none |
| the trick check | her extinguisher scored 1.0 because one spray at the start ended the fire. A strong agent at full marks was the warning. Our exact-times planner has full marks in 16 of 50 rooms; not checked for a trick | reading 16 plans |
| a program written before the run | her method on the timed task | new text in `PROGRAM_API.md`, which is a condition |
| old settings kept in `_forgood` folders | a way to keep results when a setting changes | none |

Going the other way, three things from this branch her tasks do not have:
- **The first-option control.** On the timed task a stand-in that always takes option A scores 0.641, level with Jev at 0.650. Her menu has the same order. Her Opus numbers on the alarm and the glass have not been compared with it.
- **Thinking time charged.**
- **A grid version**, where one exists for fire and timed only.

## 7. Open points that touch her tasks

- A program may import `numpy`, and every stream is seeded by the room number in a public repository. A program could redraw the future. Found Nov 29, in fire and all seven tasks. The 33 committed programs were searched and none does it.
- Her "best rule" per task is picked on the test rooms. She says so.
- The extinguisher's setting was changed after the program and the oracle found the trick. The old results are kept.

## 8. Not checked

- Her code line by line. I read the oracle, the runner's agent list and the observation.
- Anything that exists only on her cluster: saved games, logs, programs not committed.
- Whether each fast rule is the best simple rule for its task.
- Whether the fair oracle redraws exactly what an agent cannot know in each task. I read the docstring and the function names, not each branch.
- I ran nothing of hers. Her 238 tests passed here on Nov 29.

## 9. Whose question is the more relevant one (CR asked, Nov 30, 14:55)

Not a pick. What each question measures, and where the two meet in the numbers.

- **CR's question:** can this task show at all that thinking is worth its time? Three conditions, then thinking time charged. It is the entry test. HAZARD failed it, and that is why the work left HAZARD.
- **Liane's question:** how much of the gain can be had with no thinking during the run, by a rule or by a program written before it?
- In the words of Tom's brief: hers is the preparation budget $X$, CR's is the online budget $Y$ while the world moves.

**Where they meet.** The number the project needs is the part of the gain that only thinking during the run can get: the best agent that looks again during the run, minus the best agent that does all its thinking before it starts. Neither question gives that alone. Together they do.

| task | reflex | best with no thinking during the run | best that looks again during the run | what is left for thinking during the run |
|---|---|---|---|---|
| fire | 0.613 | 0.698 program | 0.836 fair oracle | 0.138 |
| alarm | 0.548 | 0.637 batched rule | 0.686 fair oracle | 0.049 |
| glass | 0.463 | 0.730 program | 0.740 fair oracle | 0.010 |
| wind | 0.517 | 0.662 program | 0.682 fair oracle | 0.020 |
| flood | 0.520 | 0.693 program | 0.729 fair oracle | 0.036 |
| people | 0.370 | 0.592 program | 0.562 fair oracle | none: the program is ahead |
| extinguisher | 0.613 | 0.739 program | 0.864 fair oracle | 0.125 |
| timed, rooms 0 to 49 | 0.562 | 0.834 one plan at the start | 0.890 planner on what is shown | 0.056 |

- Her rows are rooms 0 to 99 from her section 10. The timed row is from the board. "One plan at the start" sees the room at tick 0, which a program written before the run does not, so that row is kinder to "no thinking during the run" than hers.
- **The result neither of us had stated:** on most of these tasks, most of what thinking gains can be had before the run. What is left for thinking during the run is 0.01 to 0.05 on five of the eight, and 0.13 to 0.14 only on fire and the extinguisher.
- Two cautions. Her fair oracle is a lower bound, one command ahead, so "what is left" may be larger than shown. And the best rule or program is picked on the test rooms, so the middle column is a little high.
- So the two questions are not rivals. CR's decides whether a task belongs in a dataset about thinking time. Hers gives the bar that thinking during the run has to beat. A task can pass CR's gate and still leave almost nothing above Liane's bar: glass passes with +0.30 and leaves 0.01.
- Not judged here: which of the two Tom wants to see on Dec 1.

**Correction to the fire row (CR asked, Nov 30, 15:18).** The fire row above uses Liane's fair oracle, 0.836, so that her seven tasks share one method. It is not the best agent that thinks during the run on fire. CR's own planners on rooms 0 to 49, time not charged: 0.82 seeing the current fire, 0.94 with the cautious forecast (0.93 on 50 new rooms). Opus before every command at 0.15 s a call: 0.86. With 0.94, what is left for thinking during the run on fire is 0.94 minus 0.70, about 0.24, not 0.14. No language model is in that column for any task.

**Why the written programs are not the brute-force planner (read from the files, same day).** (a) The writer is told to: `compile.py:40` says "Prefer simple rules that cannot crash", and with the planner as teacher `compile.py:45-46` says the planner "is far too slow to run on the robot; the program should capture what it does, in rules that run in milliseconds". (b) Nothing forbids a search: `programs.py:25` allows `itertools` and `numpy`, and there is no time limit on a decision. (c) None of the five fire programs has one: no `itertools`, no loop over orders of items; 99 to 357 lines of rules; 1 to 3 ms a decision. (d) The observation does not give the fire's spread rate, so a program that searched would have to guess it; the planner-taught fire program guesses 9 ticks a cell. (e) Not tried: asking the writer for a search. So whether Opus would write one is not known. (f) A program that searches is thinking during the run. With the clock off its time is not charged, so it would blur the line between the two columns of the table.

## 10. Jev and the first-option control on her six tasks (Nov 30, 18:04)

Run on CR's "Yes, six tasks". This fills two rows of the checklist in section 3 for all six: Jev before every command, and the control from the timed task.

| task | reflex | first option, no model | Jev before every command | Jev minus reflex, 95 % interval | her program from Haiku's games | her program from the planner's games | her fair oracle |
|---|---|---|---|---|---|---|---|
| alarm | 0.501 | 0.123 | 0.528 | +0.027, -0.029 to +0.082 | 0.581 | 0.592 | 0.665 |
| glass | 0.458 | 0.310 | 0.586 | +0.128, +0.075 to +0.184 | 0.643 | 0.733 | 0.756 |
| wind | 0.505 | 0.292 | 0.583 | +0.078, +0.037 to +0.123 | 0.615 | 0.656 | 0.643 |
| flood | 0.526 | 0.308 | 0.561 | +0.036, -0.001 to +0.075 | 0.583 | 0.635 | 0.723 |
| people | 0.339 | 0.000 | 0.382 | +0.042, -0.016 to +0.100 | 0.585 | 0.509 | 0.543 |
| extinguisher | 0.598 | 0.414 | 0.697 | +0.099, +0.056 to +0.147 | 0.702 | 0.724 | 0.857 |
| timed, for comparison | 0.562 | 0.641 | 0.650 | +0.088, +0.039 to +0.135 | not written | not written | room 0 only so far |

- Rooms 0 to 49, simulator. Jev and the control are from the laptop, Nov 30. The other columns are Liane's stored rows.
- **On her six tasks the first option is far below the reflex.** It takes the most valuable item whatever is in the bag, so it banks late, and the fire or the door ends the run first. So there the menu's order is not a rule that helps, and the worry I raised in section 6 does not apply to her Opus numbers.
- **On the timed task it is the other way round,** because nothing ends the run early: collecting everything before banking works there.
- **Jev is clearly ahead of the reflex on glass, wind and the extinguisher,** and level with it on the alarm, the flood and people.
- **Jev is below her written programs on every task.**
- Her Opus on the rooms it played: alarm, rooms 0 to 14, 0.640 against Jev 0.538 on the same rooms (+0.102, -0.007 to +0.216); glass, rooms 0 to 6, 0.620 against Jev 0.465 (+0.155, -0.140 to +0.406).
- Jev: 10.6 to 47.4 calls a room, 0.14 to 0.17 s a call, real time charged. Cost 0.509 dollars for the six tasks.
