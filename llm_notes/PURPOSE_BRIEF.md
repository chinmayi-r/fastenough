# Purpose brief for the dataset

Draft by Claude, Dec 8, 2026. Step 2 of `STEPS_NEW_TASKS.md`. **Not yet read by CR.** It is built from her words; where a line is Claude's wording or Claude's addition, it says so. CR's ask, Dec 8: "it makes sense looking at a breif you write about the purpose of the whole thing, think about the others going to use it."

## Words

- **Task:** one situation in the simulated lab room. **Room:** one random layout of a task.
- **Player:** whatever chooses the robot's actions.
- **Simple rule:** a player that never thinks. **Search program:** a player that tries many orders of actions and keeps the best.
- **Real clock:** the room keeps changing for as long as the player really took to decide. **Paused clock:** the room waits.
- **Score:** a number from 0 to 1, averaged over 50 rooms.

## 1. What the dataset is for

In CR's words:

- Nov 24: "we are trying to put pressure on thinking right? such that llms can no longer take unlimited time or attempts or be used alone, while at the same time a simple reflex algo cant just win easily."
- Nov 24, on the ways to press: "one way to do this is time or destruction pressure. which is the fire task. other ways might be delicate complicate instant response".
- Nov 29: "i was talking more about what did we want dataset to research yk?"

In Tom's words, Dec 1: "have those in a solid state where other people could use them later" and "make it easy to use".

In one sentence, which is Claude's wording: a set of small robot tasks in which the room keeps changing while the player decides, built so that a player that never thinks does not win and a player that thinks as long as it likes does not win either, and in which it is known what good play scores.

## 2. Who will use it

Example user: a student in another lab who has a method that decides when to think. It may be a switch between a fast and a slow model, a thinker that can be stopped early, a program written before the run, or a mix. She wants to know whether her method beats the plain ways, and she has an afternoon.

What she needs from the dataset (Claude's list, from CR's Nov 25 message on making tasks and players easy to add, and from what the five benchmarks of 2026 offer):

- **A task that plays in minutes on a laptop.** That is the grid version.
- **One way to plug in her own player,** the same for every task.
- **A scale to read her score against:** what random play, the simple rule and the search program score on the same rooms.
- **Thinking time charged the same way for everybody,** and a switch to pause the clock, so that she can see what time alone costs her.
- **Rooms kept back** that nobody tuned anything on.
- **Proof it was not bent to tell a story:** every setting tried is written down and then fixed.

## 3. What makes a task worth adding: six yes-or-no tests

Each test names whose it is.

1. **Is the scale fair?** On 50 rooms random play scores 0.25 or less, the simple rule lands in the middle, and the search program with free thinking scores at least 0.15 above the simple rule. The simple rule is a fair one, not made weak on purpose. *CR's three conditions, Nov 17, and her Nov 30 worry "is reflex too bad".*
2. **Does no short rule win?** The best rule of one to three lines that anyone can find stays at least 0.05 below the search program. *From CR's Nov 30 question about melt; the 0.05 is from the timed task's checklist.*
3. **Is thinking needed during the run, and not only at the start?** A player that plans once and never again scores clearly below one that thinks again as things change. *Claude's addition, from the Dec 8 attack on the task ideas.*
4. **Does thinking cost something?** The same thinker scores clearly less on the real clock than with the clock paused. *CR's Nov 24 sentence, turned into a test; the 2026 benchmarks do the same.*
5. **Is it new?** It presses on thinking in a way that no task already in the set does. If it is an existing task with one change, it has another stated reason to exist. *CR, Dec 8: "is it repetative adding nothing new? if so is it valuable in any other way".*
6. **Does it make sense?** Every thing in the room has a job the robot can be told. What is hidden is something a robot would really not know. One honest sentence says where a robot would meet it. *CR's Nov 29 questions: "whats the pont for the robot?", "a robot would know the rate of fermentation if it knew the item".*

A seventh test waits on a decision of CR's: **is there a moment where a late reaction costs something?** Today a command is never interrupted, so such a moment can only sit between commands.

## 4. One task that passes, one that fails, one in between

- **Fails: the first design of the timed task, with "melt" items.** Ice whose value only falls. Test 2 fails: the rule "melting things first, plain things last" is the best play. It was dropped on Nov 30 before it was built.
- **Mostly passes: the timed task as built.** Items gain value and then spoil, each on its own clock.
  - Test 1, yes: random 0.003, simple rule 0.562, search program 0.890.
  - Test 2, yes: the best short rule tried, a simple rule that waits for an item to ripen, scores 0.626.
  - Test 3, weak: planning once at the start scores 0.834, against 0.890 for thinking again before every action. The gap is 0.056.
  - Test 4, yes: Opus scores 0.805 when its thinking is nearly free and 0.49 at its real speed.
  - Tests 5 and 6, yes by CR's own work on Nov 29.
- **In between: "burst",** the fire task until a pipe bursts and water comes. Test 5: it is the fire task with one change. Its other reason to exist was to see whether a program written for fire breaks on water it never saw. It did not: it lost 0.02. Whether that answer is worth keeping the task for is CR's and Liane's call.

## 5. What this brief does not settle

- Whether a new command may cut a walk short. That decides the seventh test.
- How to score a task where nothing is collected.
- What a real robot should do. Nothing here was checked against a real robot.
- Whether the purpose is the right one. CR said on Nov 24 that Tom's brief is not the source of truth and that she was still looking for a better idea. This brief only writes down the purpose her own messages point to.
