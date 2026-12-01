# Script for the meeting, Tue Dec 1, 11:00 to 11:30

Deck: https://claude.ai/artifact/MTRr6WDBkLumqv1Hi32WAH, 24 slides. Aim for 12 minutes of talking, so 18 are left for Tom and Liane.

Every slide below has a mark.
- **Must say.** The meeting needs it.
- **Brief.** One or two sentences, then move on.
- **Skip.** Only if someone asks.

## The six things that matter

If the time is cut to two minutes, say only these.

1. Task 3 from the task list is built. It is called the timed task. It passes the three conditions: random 0.00, reflex 0.56, planner 0.89.
2. Thinking time matters on it. If the planner stands still to think for 2 to 3 seconds before every command, it falls to the reflex.
3. Opus scores 0.81 when a call is charged 0.15 seconds, and 0.49 when it is charged its real 2.3 seconds. 0.49 is below the reflex.
4. RRARA version 1 with Jev scores 0.55, the same as the reflex. On the grid version, acting while thinking only helps if the command under way can be cut short. RRARA version 1 never cuts it short.
5. Task 8 passes the three conditions on the grid version: reflex 0.50, planner 0.80. It is not in the simulator yet.
6. I took Liane's six tasks through the same steps. With a planner, alarm, wind, flood and people pass the third condition.

## Slide by slide

### 1. Update. Skip.

### 2. Plan for this week. Brief.

"This week I planned four things. Build task 3 from the task list, objects that spoil. Take it through the same steps as the fire task. Run the language-model agents on it. Start task 8, a delicate object in hand. The first three are done. Task 8 has first numbers only."

### 3. The timed task. Must say.

"There are 8 items in the room. Three bake items, two ferment items, three plain items. A bake or ferment item starts at zero, rises to its best value, holds it, and then falls to zero. The robot is not shown the exact times. It is shown a range for each time. There is no fire in this task. The pressure comes from the clocks."

- The one detail worth saying: a bake item's clock stops when it is picked up, and a ferment item's clock keeps running in the bag.
- Do not read the six rules.

### 4. Value of an item over time. Brief.

"This is what one bake item and one ferment item are worth over time. The line is the true value. The bars are the ranges the robot is shown. If the robot comes too early the item is worth little, and if it comes too late the value is gone."

### 5. The room in the simulator. Skip.

One sentence if you stop on it: "This is the same room in the 3D simulator."

### 6. Three conditions on the grid version. Must say.

"These are the same three conditions as for the fire task. Random scores 0.00. The reflex scores 0.56. The planner, which sees only the ranges and has unlimited thinking time, scores 0.89. The gap between the planner and the reflex is 0.33, and the 95% interval is 0.28 to 0.38. The simulator gives the same score as the grid version in every one of the 50 rooms."

### 7. Thinking time charged, and time for one plan. Must say. This is the most important slide.

"Here the planner is charged for its thinking time. There are four ways to use the time."

- "If the robot stands still and thinks before every command, the planner falls to the reflex at about 2 seconds, and below it at 3 seconds."
- "If it plans once at the start, it stays at about 0.80 up to 5 seconds, because the timed items are still rising then."
- "If the reflex acts while the plan is made, and its walk is cut short when the plan is ready, the score is 0.73 at 2 seconds. It never goes below the reflex."
- "If the command under way is never cut short, the score is 0.66 at any thinking time."

"The last two lines are the fast-and-slow idea. The result is that it needs an interruptible command."

- Check 2 in one sentence: "One real plan takes 0.1 seconds at 8 items, so at 8 items the search program's own thinking time is too small to matter. At 12 items it takes 3 seconds."

### 8. Other settings on the grid version. Skip.

One sentence if asked: "I tried nine settings of the clocks and the item mix, and every one passes the three conditions."

### 9. Agents without a language model. Brief.

"These are the agents with no model. The one new number here is the planner held to one item per trip, 0.73. So about half of the gap comes from carrying several items."

### 10. All agents on the same 50 rooms. Brief.

"This is every agent on the same 50 rooms." Point at three bars: the planner 0.89, Opus 0.81, the reflex 0.56. Do not read the legend.

### 11. Agents with a language model. Must say.

- "Jev before every command scores 0.65. A control with no model, which always takes the first option on the list, scores 0.64. So on this task Jev does not add anything to the order of the list."
- "Opus scores 0.81 when each call is charged 0.15 seconds. Charged its real time, 2.3 seconds a call, it scores 0.49, which is below the reflex. The robot stands still for about half of the run."
- "RRARA version 1 with Jev scores 0.55, the same as the reflex. Jev said the reflex's command was valid in 87% of the checks."
- "RRARA version 1 with Opus ran on 3 rooms only."

If asked about cost: Opus 13.3 dollars, Jev 6 cents.

### 12 to 15. Task 8, a delicate object in hand. Must say, about one minute for the four slides: the task, the room in the simulator, three conditions, thinking time charged.

"Task 8 is the timed task with 3 of the 8 items made cups. A cup spills when the robot walks at full speed. Walking slowly is 4 times slower and spills nothing. The robot chooses the speed for every walk."

- Slide 13, the simulator picture: "This is the same room in the simulator. The yellow cubes are the cups." If asked: the cup rule is not in the simulator yet, the scores are from the grid version.
- Slide 14: "Random scores 0.02. The reflex scores 0.50. The planner scores 0.80. The gap is 0.31, and the 95% interval is 0.26 to 0.35. So it passes the three conditions on the grid version."
- Slide 15: "Charged 1 second a plan the planner scores 0.67, at 2 seconds 0.56, and at 3 seconds 0.43, which is below the reflex."
- Say this too: "The 3 cups, the 1% and the 4 times are first settings."

### 16. Task 8: one fixed speed against a speed chosen per trip. Skip.

One sentence if asked: "Choosing the speed for each trip adds 0.04 to 0.07 over the better fixed speed."

### 17 to 20. Task 3, second version: items that only spoil. Brief.

"The task list gives ice and soup as examples for task 3. Those only get worse. So this version has 5 items that start at their best and then fall, and 3 plain items. Nothing rises."

- "Random 0.01, reflex 0.70, planner 0.92. The gap is 0.21."
- "The reflex is high here, 0.70 against 0.56 in the timed task. So the rising items are what makes the timed task hard for the reflex."
- "Charged 2 seconds a plan the planner is below the reflex."

### 21. Task 14: a fixed number of plans per run. Brief.

"Task 14 is a rule that can be added to any task. On the timed task, one plan at the start scores 0.83, five plans 0.87, and a plan before every command 0.89. So a limit on the number of plans changes little on this task."

### 22. Additions to Liane's six tasks. Must say, and say whose work it is first.

"The six tasks, their rules and the fair oracle are Liane's. What I added is the steps of the fire task on the same rooms."

- "A grid version of all six. It is made from the tasks' own rule code, and it gives the simulator's score in every stored run."
- "A planner for five of them. It is the fire planner with the door, the glass, the wind, the water and the person added."
- "With that planner, alarm, wind, flood and people pass the third condition. For wind the gap was 0.14 with the fair oracle, and it is 0.24 with the planner."
- "When the planner is charged 2 seconds a decision, it is at the reflex or below it on alarm, wind and flood."

What is not finished, if asked: glass has 26 of 50 rooms; the extinguisher has no planner, because a spray changes the fire; nothing of this was played in the simulator, only on the grid version, which equals the simulator for the fast rules.

### 23. What the runs say. Must say. This is the slide to end on.

Seven results, each with its numbers. Read the bold part of each line and one number. These are the surprising ones:

- Opus is below the reflex when its real time is charged: 0.49 against 0.56.
- Jev adds nothing to the order of the list on the timed task: 0.65 against 0.64. On fire it does: 0.68 against 0.41.
- RRARA version 1 with Jev is at the reflex: 0.55. Acting while thinking needs a command that can be cut short: 0.73 against 0.66.
- One plan at the start gets most of the gain: 0.83 against 0.89.
- When items only spoil the reflex scores 0.70, so the rising items are what it fails on.
- Task 8: a reflex that walks slowly with a cup is worse than one that always walks fast, 0.46 against 0.50.
- Liane's wind task passes with a planner, +0.24, where it was +0.14 with the fair oracle.

### 24. Next. Must say.

Read the four items. Then ask the questions below.

## Not on the slides. Decide before the meeting whether to say them.

Both were found in the simulator this morning. Both are in Liane's code, so it may be better to tell her directly than on a slide.

1. **The alarm's door.** "In the alarm task the door shuts when the centre of the robot has left the doorway, but the back half of the robot is still in it. The robot then cannot move for the rest of the run. It happened to the reflex in 4 of 50 rooms."
2. **Walking in water or with a person.** "Walking in water or with a person takes about 15 ticks a cell, not the 8 that the task tells the agents."

## Questions for Tom

1. "RRARA version 1 never interrupts a command. On the grid version, interrupting is what makes acting while thinking work. Should the next method be RRARA with a command that can be cut short?"
2. "Opus is good only when its thinking is nearly free. Is the real call time the right thing to charge, or a fixed time per call?"
3. "For task 8, which clock should go under it, the fire or the timed items?"
4. "Should every task in the dataset go through the same steps: grid version, planner, three conditions, thinking time charged?"

## What you can leave out without losing anything

- Slides 1, 5, 8 and 16.
- The legend on slide 10.
- Every 95% interval except the one on slide 6.
- The names of the fast rules.
- Rooms 50 to 99. One sentence only if asked: "On 50 new rooms the numbers are 0.01, 0.62 and 0.91."
