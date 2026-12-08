# Lessons from making the timed task: what CR wants from a task

Written Dec 8, 2026, by Claude, on CR's ask of that morning: "read your own past chat and hazard past chat for all the back and forth i did when making the time delay task. then tell me extract general lessons from what i watn in terms of makes sense of plot, makes sense for robot to actually making a thinking slow thinking fast task subjectively and objectively."

## What was read

- Every message CR typed in any chat of this project from Nov 24 to Dec 1, 2026: 147 messages, collected in `G:\iw-thinking-fast\results\next_step_dec07\raw\cr_messages_nov24_dec01.txt`. About 25 of them are about what a task should be. The rest are go-aheads, slides and code layout.
- The records of the night of Nov 29 to 30: `PLAN.md` section 12, `NOTES.md` entry "Nov 30 (01:40)", and `TIMED_ITEMS_SPEC.md` with its checklist of 32 points.
- Not read: Claude's own replies in those chats, word for word. Where a lesson rests on what Claude proposed, it is taken from the spec file.

## Words

- **The timed task** is the one CR calls "the time delay task". Items sit in a room. Each has its own clock. A **bake** item gains value, stays at its best for a while, then burns. A **ferment** item does the same but keeps going in the robot's bag. A **plain** item never changes. The robot is shown only a range for when each clock ends.
- **Melt** was a kind of item in the first proposal: ice whose value only falls. It was dropped.
- **The simple rule** never thinks: most valuable item first. **The search program** tries many orders of actions and keeps the best.
- Times below are US Eastern.

## A. The story makes sense

1. **Every part of the story needs a reason that fits the task.**
   - CR, Nov 29, 23:05: "isnt this the spoiling task? does it even make sense with fire?"
   - In the timed task: the fire was taken out. Items change because of their own clocks.
2. **Each thing in the room has a job for the robot, and you can say what it is.**
   - CR, Nov 29, 23:59: "mest whats the pont for the robot? pick up before metls fully?"
   - In the timed task: a melt item's only job was "hurry". A bake item's job is "come at the right moment".
3. **For every choice, ask why this one and not another.**
   - CR, Nov 29, 23:58: "melt, bake and plain items why these specifically?"
   - In the timed task: that question is what removed melt.

## B. It makes sense for a robot

4. **The robot knows what a normal thing does. What is hidden must be something that really is uncertain.**
   - CR, Nov 29, 23:08: "a robot would know the rate of fermentation if it knew the item."
   - In the timed task: the usual length of each phase is told to the robot. What it cannot know is how fast this one item is going today.
5. **What the robot is shown is what a real display would show.**
   - CR, Nov 29, 23:15: "it can see a range but not exactly, ranges tget smaller and smaller closer to time".
   - In the timed task: a "time remaining" range that narrows.
6. **Surprises stay believable.**
   - CR, Nov 29, 23:25: "when range says 1-2 mins left 4 mins could happen but 20 mins is stretching it".
   - In the timed task: the true time never runs past 2.8 times what was shown.
7. **Realistic is the aim. A stretched version is allowed as a stress test, and it is called that.**
   - CR, Nov 29, 23:08: "can you think of realistic of just stretching realism tasks as stress tests?"
   - The checklist's point 28: each kind is something a robot in a kitchen or lab would meet.

## C. It really needs slow thinking and fast reaction

8. **If one plain rule wins, the task is worthless.**
   - CR, Nov 30, 00:00: "wait then youll never so plain cause better to just pick up melting objects instead right?"
   - In the timed task: with melt and plain items the best play was "melting things first, plain things last". Nothing to think about. The checklist's point 20 now forbids it.
9. **The future must not be readable from one look.**
   - CR, Nov 29, 23:11: "bt still predictable right? just need to see how much fermented in half hour and extrapolate right?"
   - In the timed task: the speed is redrawn as the clock runs, so one look explains under half of what is left (0.43).
10. **Every part must change the best play. A part that never matters is taken out.**
    - Same message as lesson 8: the plain items "never" got picked.
    - In the timed task: plain items became errands. The robot reaches a rising item early and must choose: wait there, or do an errand and come back.
11. **The task presses on thinking from both sides.**
    - CR, Nov 24, 14:32: "we are trying to put pressure on thinking right? such that llms can no longer take unlimited time or attempts or be used alone, while at the same time a simple reflex algo cant just win easily."
    - In the timed task: waiting for the best plan costs value, and the simple rule arrives at the wrong moments.
12. **Different tasks press in different ways. A task is not fire again.**
    - CR, same message: "one way to do this is time or destruction pressure. which is the fire task. other ways might be delicate complicate instant response, thingk of others right?"
    - CR, Dec 8: "last time remeber everything was ofshoot of fire so we creted a new task?"

## D. By feel and by numbers

13. **It must be known that a room can be solved.**
    - CR, Nov 29, 23:29: "is final time ceided already cause otherwise how you know solvable or close to solvable".
    - In the timed task: every clock's end is fixed when the room is made. A search program that is told the true ends scores 0.959.
14. **Close to solvable when everything is known, clearly rougher with only what is shown.**
    - CR, Nov 29, 23:21: "close to solvable with exact times but rougher with ranges?"
    - In the timed task: 0.959 with true ends, 0.890 with the ranges.
15. **Every task goes through the same steps as fire.**
    - CR, Nov 30, 06:17: "we are not folowing same steps as we did for fire? did we make brute force planner to show how perfect planner performs with all info then ranges info".
16. **A number that looks too good is doubted.**
    - CR, Nov 30, 06:35: "im worried about so easily above 0.9? is reflex too bad for it to be so low comparatively? of planner has more info for ranges no way to restrict that too?"
    - Two checks follow from it: the simple rule is not made weak on purpose, and the search program sees no more than an agent sees.
17. **Ask whether it can be cheated.**
    - CR, Nov 29, 23:54: "it is possible to hack this the robot looking only at ranes? because internally final time fixed".
    - In the timed task: four ways to cheat were written down as checklist points 29 to 32.
18. **Settings must not be turned until the numbers tell a story.**
    - CR, Nov 24, 21:08: "wheneeve i tweak things, the reflex how many objects how good the llms, everything changes ... i can always tweak anything to say anything."
    - CR, Dec 1, 15:32: "im worried you can turn knowbs to make the data look like anything".
    - In the timed task: every setting tried is written in a table, then frozen before any agent is compared.
19. **Rules are written in maths, not in general words.**
    - CR, Nov 29, 23:29: "plase tell in math make a rule, however complicated you want ... for everythign nit a generic statement."

## E. How the work is done

20. **The design is attacked on paper before anything is built.**
    - CR, Nov 29, 23:29: "disregard all of my suggestions for this, ensure you truly diregarded, make new rules look at my suggestions again, make it better, iterate until you make a checklist of every nitpicky objecctives this task has to fulfilll and do it".
    - In the timed task: the first proposal had seven kinds of item. Her questions cut it to three before a line of code existed.
21. **One worked example, start to finish.**
    - CR, Nov 29, 23:51: "can you give an eg of how an ferment event woud go from tart to finish? both tru time and curretn true rate and whats published to robot?"
22. **The purpose is checked, and the purpose is hers, not the brief's.**
    - CR, Nov 29, 23:11: "look at ori brief what do we want from this. does this acomplish that".
    - CR, Nov 24, 21:08: "you put too much imp on the brief. tom wrote it on one thought."
23. **The steps are the same for every task, so that other people can add a task or a player.**
    - CR, Nov 25, 13:06: "easy to add new tasks, and within those tasks clear cut way ot add agents rules ... all that should be standard in some way/hot swappable?"

## What this changes in the step list

- Lesson 20 goes against building each idea as soon as it passes a first look. The order is now: every idea on paper, attacked, shown side by side; then built.
- Lessons 8, 9, 10, 13, 16 and 17 become tests that each idea must pass on paper.
