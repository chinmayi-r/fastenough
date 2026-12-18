# Purpose brief for the dataset

Second draft by Claude, Dec 8, 2026. Step 2 of `STEPS_NEW_TASKS.md`. **Not yet read by CR.** A helper that had seen none of the chat checked the first draft. It found that four of the six tests could be passed by anything, that three of CR's asks were missing, that lines were credited to CR that are Claude's or Liane's, and that the worked cases had wrong labels. This draft answers those.

CR's ask, Dec 8, in full: "it makes sense looking at a breif you write about the purpose of the whole thing, think about the others going to use it. is it repetative adding nothing new? if so is it valuable in any other way that makes it worth the effort of making it by us and them for making an alsg for it?"

## Words

- **Task:** one situation in the simulated lab room. **Room:** one random layout of a task. **Score:** a number from 0 to 1, averaged over 50 rooms.
- **Player:** whatever chooses the robot's actions. **Command:** one instruction to the robot, for example "fetch item 3". Today a command runs to its end; the player is asked again only between commands.
- **Simple rule:** a player that never thinks. **Search program:** a player that tries many orders of actions and keeps the best. **Opus:** a strong, slow AI model.
- **Real clock:** the room keeps changing for as long as the player took to decide. **Paused clock:** the room waits.
- **Grid version:** the task on a grid of squares, without the 3D room. It plays in seconds.
- **Melt:** an item kind in an early design of the timed task. Ice, whose value only falls. It was dropped.

## 1. What the dataset is for

CR has not stated a purpose as settled. The nearest thing is a sentence she put to Claude as a question on Nov 24, inside a message about how to write a document:

- "we are trying to put pressure on thinking right? such that llms can no longer take unlimited time or attempts or be used alone, while at the same time a simple reflex algo cant just win easily. for eg, one way to do this is time or destruction pressure. which is the fire task. other ways might be delicate complicate instant response, thingk of others right?"

So her list of ways to press is open: time, destruction, something delicate, something complicated, an instant response, and others.

Two more of her lines belong here:

- Nov 29: "i was talking more about what did we want dataset to research yk?"
- Nov 24, about Tom's written brief: "you put too much imp on the brief. tom wrote it on one thought."

Tom, Dec 1: the tasks "in a solid state where other people could use them later", and "make it easy to use".

One sentence, in Claude's wording, to be corrected by CR: a set of small robot tasks in which the room keeps changing while the player decides, built so that an AI model cannot do well by taking unlimited time or by working alone, and a simple rule cannot win easily.

## 2. Who will use it, and what they need

Example user: a student in another lab who has a method that decides when to think. Example of such a method: a small fast model that acts, and a large slow one that it may stop and ask. She has one afternoon and wants to know whether her method beats the plain ways.

- **Easy to add a task and a player.** CR, Nov 25: "easy to add new tasks, and within those tasks clear cut way ot add agents rules".
- **A task that plays in minutes on a laptop.** That is the grid version. Claude's point.
- **A scale to read a score against:** what random play, the simple rule and the search program score on the same rooms. From CR's three conditions.
- **Rooms kept back** that nothing was tuned on, and **every setting tried written down, then fixed.** Both are Liane's, Nov 25.
- **The clock can be paused,** so that the user sees what time alone costs her method. From the 2026 benchmarks; Claude read only their summary pages.

## 3. The tests a task must pass

Two kinds. **Paper tests** are answered before anything is built, by working one example room by hand, and then attacked by a helper that tries to break the answer. **Built tests** need the grid version and 50 rooms.

### Paper tests

- **P1. Are the three reference players fixed before any tuning?** Written down: what the simple rule is for this task and why it is not weak on purpose; what the search program is allowed to see. *From CR's question of Nov 30: "is reflex too bad for it to be so low comparatively? of planner has more info".*
- **P2. Does no short rule win?** Write the best rule of one to three lines you can find and work its score on the example room next to the best play. *From CR's question about melt, Nov 30. Example of a fail: with melt items, "melting things first" was the best play.*
- **P3. Does every part change the best play?** *CR, Nov 30: "then youll never so plain".* Example of a fail: plain items next to melt items were never worth picking first.
- **P4. Does the best plan change during the run, because of something that could not be known at the start?** Say what is hidden, when it is revealed, and how many times in a run. *Claude's, from the Dec 8 attack: in 14 of 20 new ideas all the thinking fitted into the first second.*
- **P5. Is there a moment that needs a quick reaction, and does it exist under today's rule that a command is never interrupted?** Say whether that moment is a reflex with one right answer, or a change of plan under a deadline. Only the second needs both speed and thought. *CR, Dec 8: "tasks that require both thinking and fast reaction". The attack found this in 3 moments out of 20 ideas.*
- **P6. Is a room known to be solvable?** *CR, Nov 29: "how you know solvable or close to solvable".* Example: in the timed task every clock's end is fixed when the room is made.
- **P7. Are the ways to cheat written down?** *CR, Nov 29: "it is possible to hack this".*
- **P8. New or a repeat, and if a repeat, is it worth the effort?** Name the closest built task. If it is that task with one change, say what building it costs us, and what a user would learn from it that the original does not show. *CR's full sentence, quoted at the top.* Nine of the 11 built tasks are the fire task with a change (combo is three changes at once, and wind's change has three parts): the fire task with one change.
- **P9. Where would a robot meet this?** One honest sentence. What is hidden must be something a robot would really not know. A stretch is allowed if it is called a stress test. *CR, Nov 29: "a robot would know the rate of fermentation if it knew the item", "realistic of just stretching realism tasks as stress tests".*
- **P10. Are there levels?** Name two separate dials: how hard the reasoning is, and how tight the time is. Give an easy, a middle and a hard setting. *CR, Dec 8: "different levels of difficulties". Keeping the two dials apart is a design rule of one 2026 benchmark.*

### Built tests

- **B1. The entry gate.** Random play scores at most 0.25. The search program, seeing only what a player sees and with free thinking, scores at least 0.15 above the simple rule. The simple rule is not near the top. *The idea of three conditions is CR's, Nov 17. The two numbers were Claude's proposal, accepted by CR on Nov 23.* CR on passing this gate, Nov 30: "u seless no one cares ... i could go rn tweak some things andeverything will will be compliant." So B1 lets a task in; it is not a finding.
- **B2. The short rule, measured.** The best short rule found stays at least 0.05 below the search program.
- **B3. Thinking again must pay when thinking costs time.** With each thought charged, a player that thinks again during the run beats one that plans once at the start, by at least 0.05. *Claude's proposal, the number included.*
- **B4. What the clock costs, reported.** The same thinker with the clock paused and on the real clock. This is a number to report, not a pass or fail: on the six tasks that have Opus runs (fire, alarm, glass, combo, burst, lockdown) every score falls to between a third and a half (lockdown keeps 36 %, combo 46 %, burst 51 %), so everything would pass. Wind, flood, a person to bring out and the extinguisher have no Opus run, so this is not known for them. (Corrected Dec 8 after the check of the second batch.)
- **B5. The paused version can be played well.** A player that is told everything scores high, and a person has played it by hand. *From two 2026 benchmarks.* Nobody has played any of the 11 tasks by hand.
- **B6. The grid version gives the 3D room's scores,** room by room. *CR's practice since the fire task.*

### To state for every task, though not a test

- What the robot does while its player is thinking: stands, or lets the simple rule act. On the timed task that choice moves the score from 0.619 to 0.731 at 2 seconds a thought, but only if the simple rule's walk can be cut short when the thought arrives. With today's rule, where a walk always runs to its end, it is 0.653 (`NOTES.md`, table of Nov 30, grid version and 3D room equal in 50 of 50 rooms).
- Whether thinking time also shortens the run.

## 4. The tests tried on four cases

- **The first design of the timed task, with melt: fails P2 and P3.** Dropped before it was built.
- **The timed task as built: passes the gate, fails B3.**
  - B1, yes: random 0.003, simple rule 0.562, search program 0.890 seeing only the shown ranges. Two other search programs exist: 0.917 planning over several possible futures, 0.959 when told the true clock ends.
  - B2, yes: the best short rules tried score 0.626 (a simple rule that waits for an item to ripen) and 0.641 (always take the first option on the list).
  - B3, no: with 2 seconds charged for each thought, planning once at the start scores 0.805. Thinking again before every action scores 0.619 standing still. If the simple rule acts meanwhile it scores 0.653 under today's rule (a walk is never cut short) and 0.731 if a walk may be cut short. All three are below 0.805. With free thinking the order is the other way, but only by 0.056.
  - B4: Opus scores 0.805 when each answer is charged 0.15 seconds, and 0.49 when charged its real 2.3 seconds. The 0.15 seconds is a pretended time, not a paused clock, and both numbers are as the Della chat reported them: neither row file is on the laptop.
- **Burst (the fire task until a pipe bursts and water comes): a repeat, P8 open.** The program written for fire scores 0.688 on burst, against 0.698 on fire, so it barely loses. But a program written for burst itself scores 0.844. That contrast is overstated: 0.844 is the best of five burst writes (mean 0.794) and 0.698 is the worst of five fire writes (mean 0.761). And in numbers burst is the fire task: the simple rule scores 0.602 on burst against 0.598 on fire, with the same score in 41 of 50 rooms. (Corrected Dec 8 after the check of the last batch.) Whether that is worth a task of its own is CR's and Liane's call.
- **Wind: fails B1 with Liane's search player on rooms 0 to 49** (run Nov 27 to 28), with a gap of 0.14 to the simple rule. On rooms 50 to 99 the same player is 0.19 above and passes, so wind's B1 depends on which rooms as well as on which search program. That gap is to Liane's search player (run Nov 27 to 28, worked out in the Nov 30 audit), not to a search program that sees only what a player sees. CR's own search program on wind scores 0.746 against 0.505 for the simple rule, 0.240 above, on 50 rooms of the grid version (`NOTES.md`, table of Dec 1). By that number wind passes B1. So wind's B1 depends on which search program is used. (Corrected Dec 8, 09:28, after the check of the built tasks.)

## 5. What this brief does not settle

- Whether a new command may cut a walk short. Without it, P5 can only be answered "between commands".
- How to score a task in which nothing is collected, and what its simple rule is.
- What a real robot should do. Nothing here was checked against one.
- Whether the purpose is the right one. That is CR's.
