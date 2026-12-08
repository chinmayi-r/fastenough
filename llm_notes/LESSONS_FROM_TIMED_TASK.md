# Lessons from making the timed task: what CR wants from a task

Third version, Dec 8, 2026, 07:45. A second helper checked the second version: every quote and number it checked was exact, four lessons were still marked as CR's that are Claude's readings, two results that cut against the task were missing, and Part 0 was incomplete. Fixed here. Second version, Dec 8, 2026, 07:41, by Claude. The first version of 07:33 was checked by a helper that had seen none of the chat. It found that six lessons said more than CR's words, two facts were wrong, "by feel" was missing, and the melt story could not be retold. This version answers those faults.

CR's ask, Dec 8: "read your own past chat and hazard past chat for all the back and forth i did when making the time delay task. then tell me extract general lessons from what i watn in terms of makes sense of plot, makes sense for robot to actually making a thinking slow thinking fast task subjectively and objectively."

## What was read, and how to read this file

- Every message CR typed in any chat of this project from Nov 24 to Dec 1, 2026: 147 messages, in `G:\iw-thinking-fast\results\next_step_dec07\raw\cr_messages_nov24_dec01.txt`. About 35 are about what a task should be.
- The records of that night: `PLAN.md` section 12.1, `NOTES.md` entry "Nov 30 (01:40)", and `TIMED_ITEMS_SPEC.md`.
- Not read word for word: Claude's own replies in those chats. Where the story needs them, they are taken from `PLAN.md`.
- **Every lesson says whose it is.** "CR" means she said it. "Claude, from CR's question" means she asked and Claude drew the rule. "Liane" means it came from Liane.
- Times are US Eastern.
- One doubt about the ask itself: "subjectively and objectively" may mean two ways of judging, by feel and by numbers. It may also mean that the task should both feel like, and measure as, a task of slow thinking and fast reaction. This file takes both: part D pairs each of her feel tests with the number that checks it.

## Words

- **Task:** one situation in the simulated lab room. A robot carries items to a safe strip while something changes.
- **The fire task:** the first task. Fire spreads, and items in the fire lose value.
- **The timed task:** the task CR calls "the time delay task". No fire. Each item has its own clock.
- **A phase:** one stretch of an item's clock. A **bake** item has three: its value rises for about 12 seconds, stays at its best for about 4, then burns away in about 2. Think of bread in an oven.
- **A ferment item:** rises for about 14 seconds, is at its best for 8, then sours over 8. It keeps going while it is in the robot's bag. Think of dough that must reach the fridge.
- **A plain item:** never changes. It is an errand: something to fetch whenever there is time.
- **A melt item:** in the first proposal only. Ice: its value only falls.
- **The shown range:** the robot is not told when a phase will end. It sees "between this and that many seconds left".
- **Score:** the share of all the items' value that was saved, from 0 to 1, averaged over 50 rooms.
- **The simple rule:** a player that never thinks. Most valuable item first, then home. CR and the code call it the reflex. On the timed task it scores 0.562.
- **The search program:** a player that tries many orders of actions and keeps the best. CR and the code call it the planner. On the timed task, seeing only the shown ranges, it scores 0.890.
- **Jev:** a small fast AI model. **Opus:** a strong slow one. CR writes "llms" for both.
- **The brief:** Tom's three-page project description of September.
- **The checklist:** the list of 32 things the timed task has to fulfil, in `TIMED_ITEMS_SPEC.md`. Claude wrote it on CR's order.

## Part 0. The night melt was dropped

This is the part CR asked about on Dec 8: "where is the part where there used to be ment ect and we changes to ferment bake ect?"

1. **Nov 29, 23:05.** CR took the fire out: "isnt this the spoiling task? does it even make sense with fire?"
2. **23:08.** CR gave the plot: "robot has to do a series of task while tending to something decaying? maybe more than decaying do fermenting, so after some time it has to go in while the robo has other tasksto do". And doubted it in the same breath: "a robot would know the rate of fermentation if it knew the item."
3. **23:11.** CR: "bt still predictable right? just need to see how much fermented in half hour and extrapolate right? and look at ori brief what do we want from this. does this acomplish that which of these acomplishes that". So that night she used Tom's brief as a test of the idea.
4. **23:15 to 23:25.** CR's suggestion, put as a question: "ok you can make the fermenting obsured in that it can see a range but not exactly, ranges tget smaller and smaller closer to time and rate of moving forward vriesi by +- some func of size of range rn?" At 23:25 she spelled out her rule for the speed: "rate +- range per range. so range first 20, can cahnge from what it was throuhout prev range by +-20 then range 10 can chage from what it was in 20 range in +-10". Example: when the display says 20 seconds left, the speed may shift by up to that much; when it says 10, by up to 10. The spec kept this idea and changed three details of it (spec section 8).
5. **23:29.** CR ordered a fresh start: "disregard all of my suggestions for this ... make new rules look at my suggestions again, make it better, iterate until you make a checklist of every nitpicky objecctives this task has to fulfilll and do it".
6. **After that, Claude proposed seven kinds of item:** melt (ice), bake (bread in an oven), ferment (dough for the fridge), stir (a pot that must be stirred three times), rot (bad fruit that spoils what lies near it), plain (an errand) and late (an item that only arrives later). Ferment was on this list from the start and came from CR's own 23:08 message. For a first build Claude picked three: melt, bake and plain. Its reason, in the spec's section 9: those three were enough to test the clock and the shown range. That choice was Claude's.
7. **23:58.** CR: "melt, bake and plain items why these specifically?"
8. **23:59.** CR: "mest whats the pont for the robot? pick up before metls fully?"
9. **Nov 30, 00:00.** CR found the hole: "wait then youll never so plain cause better to just pick up melting objects instead right?"
10. **Claude's answer,** as `PLAN.md` records it: melt alone is a race, like the fire. With melt and plain items the best play is one line: clock items first, plain items last. Example of that one line at work: two blocks of ice and three plain items in a room; whatever the layout, going for the ice first is right, so no thought is needed. Plain items earn their place only next to an item with a window. A window is the stretch of time when an item is at its best: too early it is worth little, too late it is spoiled. There the robot arrives early and must choose between waiting and an errand. Claude then proposed bake, ferment and plain, with melt out.
11. **01:36,** 96 minutes later. CR: "yes. melt has to stay out and be good before starting to melt. but thats just ferment? or actually better yet rotting lol". Her "yes" answered the proposal of bake, ferment and plain with melt out (`NOTES.md`, entry "Nov 30 (01:40)"). The rest of the sentence, in plain words: for melt to be worth having, the item would have to stay good for a while before it starts to go. But an item like that is a ferment item without the rising part. Or it is fruit that sits fine and then rots.
12. **What came out.** Melt dropped. A room has 3 bake, 2 ferment and 3 plain items. Claude also added a fourth kind, "keep" (good for a while, then spoils: her rotting fruit), with zero items of it in a room, without asking her. The other proposed kinds (a pot to stir, fruit that spoils its neighbours, items that arrive late) were put off, not thrown out.

**The two general lessons of that night** (Claude, from CR's questions):

- An item whose value only falls makes the task a race. A race is the fire task again.
- A new kind that turns out to be an old kind in other clothes is not new. Her words: "but thats just ferment?"

**Why this night was not in the step list of Dec 8.** On the morning of Dec 8 CR sent one long message asking for new tasks, and Claude turned it into a list of steps. It wrote that list from the one message, before reading anything about how the timed task had been made. A helper, a second copy of Claude that had seen none of the chat, then advised: do not build any idea until CR has seen all ideas side by side. Claude overruled that advice by quoting her sentence "cant you do the rest of the idea doc one by one?". Had the history been read first, the list would have put checks on paper before building from the start, because that is what this night shows.

## A. The plot makes sense

- **A1. The plot is hers: several jobs at once, while something needs tending.** Whose: CR.
  - CR, Nov 29, 23:08: "robot has to do a series of task while tending to something decaying?"
  - In the timed task: plain items are the other jobs; bake and ferment items are what needs tending.
- **A2. Every part needs a reason that fits.** Whose: Claude's reading of one question of CR's about fire.
  - CR, Nov 29, 23:05: "does it even make sense with fire?"
  - In the timed task: fire has no reason to be in a room about timing, so it is out.
- **A3. For each thing in the room, say what the robot is meant to do with it.** Whose: CR.
  - CR, Nov 29, 23:59: "whats the pont for the robot?"
  - In the timed task: a bake item's point is "be there when it is ready". Melt's only point was "hurry".
- **A4. Ask why this choice and not another.** Whose: CR.
  - CR, Nov 29, 23:58: "why these specifically?"
  - In the timed task: Claude could not defend melt once asked.
- **A5. The robot travels to things and does the right thing at the right moment.** Whose: CR.
  - CR, Nov 29, 23:21: "robot has to travel to them ans pick up at right time or top or put away or watever?"
  - In the timed task: picking a bake item stops its clock; a ferment item must also be carried home in time.

## B. It makes sense for a robot

- **B1. A robot knows what a normal thing does. What is hidden must really be uncertain.** Whose: CR.
  - CR, Nov 29, 23:08: "a robot would know the rate of fermentation if it knew the item."
  - In the timed task: the robot is told the normal length of every phase. It is not told how fast this one item is going.
- **B2. The exact end is hidden behind a range that narrows.** Whose: CR.
  - CR, Nov 29, 23:15: "ok you can make the fermenting obsured in that it can see a range but not exactly, ranges tget smaller and smaller closer to time".
  - Her aim here was to hide the end, so that it cannot be read off. That the range looks like a "time remaining" display is Claude's addition, checklist point 28.
- **B3. Surprises stay believable.** Whose: CR for the feel, Claude for the number.
  - CR, Nov 29, 23:25: "when range says 1-2 mins left 4 mins could happen but 20 mins is stretching it".
  - In the timed task: a phase never takes more than 2.8 times its normal length.
- **B4. Realistic, or a stretch used as a stress test? She asked; she did not decide.** Whose: CR's open question.
  - CR, Nov 29, 23:08: "can you think of realistic of just stretching realism tasks as stress tests?"
- **B5. Close to a real robot: three dimensions, and no need for a perfect simulator.** Whose: Claude's reading. Her words below describe earlier papers, said a day later while writing a slide. As a rule for tasks it is a reading.
  - CR, Nov 30, 22:39, on why earlier work could not be used: "mostly 2d or requireing unrelistic conditions like perfect simulaton".
  - CR, Nov 25, 13:25: "'2d toy' and '3d sim versions'? so like i did we can have the play then 3d?"
  - In the timed task: a grid version to try rules fast, then the same room in the 3D simulator.

## C. It really needs slow thinking and fast reaction

The slow side:

- **C1. If one short rule gets the best score, there is nothing to think about.** Whose: Claude, from CR's question.
  - CR, Nov 30, 00:00, noticed that plain items would never be picked. Claude drew the rule from it.
  - In the timed task: with melt and plain items, "clock items first" was the best play. The checklist's point 20 says no short rule may come within 0.05 of the search program. That point was already in the checklist, written at about 23:40; her question twenty minutes later showed that Claude's own first build broke it.
- **C2. The future cannot be read from one look.** Whose: CR.
  - CR, Nov 29, 23:11: "just need to see how much fermented in half hour and extrapolate right?"
  - In the timed task: an item's speed keeps changing. Knowing its speed now predicts less than half of how long it still needs.
- **C3. Every part changes what the best play is.** Whose: Claude, from the same question of CR's as C1.
  - CR, Nov 30, 00:00: "then youll never so plain".
  - In the timed task: plain items became errands that compete with waiting.

The fast side, with the numbers that exist (timed task, 50 rooms):

- **C4. Thinking has to cost something real.** Whose: CR for the purpose, the numbers from the runs.
  - CR, Nov 24, 14:32: "we are trying to put pressure on thinking right? such that llms can no longer take unlimited time or attempts or be used alone, while at the same time a simple reflex algo cant just win easily."
  - The search program that stands still to think before every action: 0.890 if thinking is free, 0.619 if each thought takes 2 seconds, 0.024 at 10 seconds. The simple rule: 0.562.
  - If the simple rule keeps acting while the search program thinks, the score holds at about 0.62 even at 10 seconds.
  - A result that cuts against the task: a player that plans once at the very start and then just follows that plan scores 0.834 with free thinking and still 0.763 when the one plan costs 10 seconds. From 1 second a thought upward that is the best way of all. So on this task, thinking again during the run is worth little.
- **C5. A result that does not flatter the task.** Whose: the runs.
  - The small model Jev, asked before every action: 0.650. A player that always takes the first option on the list, with no model at all: 0.641. So on this task Jev's thinking added nothing.
  - Opus scored 0.805 when each answer was charged 0.15 seconds, and 0.49 when charged its real 2.3 seconds, which is below the simple rule.
- **C6. Different tasks press in different ways.** Whose: CR.
  - CR, Nov 24, 14:32: "one way to do this is time or destruction pressure. which is the fire task. other ways might be delicate complicate instant response, thingk of others right?"

## D. By feel, each paired with the number that checks it

These are CR's own judgments by feel. Next to each is the number Claude attached to it.

- **"does it even make sense with fire?"** No number. It is a judgment about the plot.
- **"whats the pont for the robot?"** To be checked by: taking the kind out and seeing whether the best score changes. Checklist point 26. Planned, not done.
- **"then youll never so plain"** To be checked by: counting how often the search program picks each kind. Not done; no such count is in any file.
- **"4 mins could happen but 20 mins is stretching it"** Checked by: the limit of 2.8 times the normal length.
- **"still predictable right?"** Checked by: how much one look explains. 0.43, under half.
- **"im worried about so easily above 0.9? is reflex too bad for it to be so low comparatively?"** (Nov 30, 06:35) Checked by: trying better short rules beside the simple one, and making sure the search program sees only what a player sees.
- **"but thats just ferment? ... rotting lol"** No number. It is the test "is this an old kind in other clothes".
- **A feel test that has no number yet:** would a person watching the robot say "yes, that needed a quick reaction" and "yes, that needed thought"? Nobody has played the timed task by hand.

## E. By numbers

- **E1. Random play scores low, and the simple rule does not score high.** Whose: CR. On the timed task random play scores 0.003.
  - CR, Nov 25, 13:06: "exp with diff settings till random low reflex low?"
- **E2. It is known that a room can be solved.** Whose: CR.
  - CR, Nov 29, 23:29: "is final time ceided already cause otherwise how you know solvable or close to solvable".
  - In the timed task: every clock's end is fixed when the room is made. The search program told the true ends scores 0.959.
- **E3. Close to solvable when everything is known, rougher with what is shown.** Whose: CR.
  - CR, Nov 29, 23:21: "close to solvable with exact times but rougher with ranges?"
  - In the timed task: 0.959 against 0.890.
  - A result that cuts against the task: a second search program that also sees only the ranges, but plans over several possible futures, scores 0.917. Then the gap is 0.042. The checklist asked for at least 0.05, so that point is just missed.
- **E4. She asked whether the search program is the better test of "solvable", and where Liane's slow search player belongs.** Whose: CR's question, not a rule. Liane calls her search player the "oracle".
  - CR, Nov 30, 15:59: "isnt a planner better represetation of whether a task is solvvable or not?" And 16:00: "this should be part of results not as a diagnostic like planner is? ... so oracle should be with llm or with planner more suited/". She was asking, and no answer is on record here.
- **E5. Rules in maths.** Whose: CR.
  - CR, Nov 29, 23:29: "plase tell in math make a rule, however complicated you want ... for everythign nit a generic statement."
  - In the timed task: the clock and the range are formulas in the spec file.
- **E6. Can it be cheated?** Whose: CR's question; the four ways found are Claude's.
  - CR, Nov 29, 23:54: "it is possible to hack this the robot looking only at ranes?"
  - The four ways. Knowing the room's number: every room is made from its number, so whoever knows it can rebuild every clock. Reaching into memory: a written program runs inside the same process as the room and could read the true ends. Playing a room twice: the second time the ends are known. Running the random numbers backward: the speeds seen so far reveal the draws, and the generator is not built to resist that.
- **E7. Settings tried are written down and then fixed.** Whose: Liane, Nov 25, as `PLAN.md` section 11.5 records it.

## F. How the work is done

- **F1. Start over, then compare with her suggestions, then a checklist, then do it.** Whose: CR.
  - CR, Nov 29, 23:29, quoted in Part 0, point 5.
  - "On paper before building" is Claude's reading of this, not her words.
- **F2. One worked example from start to finish.** Whose: CR.
  - CR, Nov 29, 23:51: "can you give an eg of how an ferment event woud go from tart to finish? both tru time and curretn true rate and whats published to robot?"
- **F3. The same steps as fire, for every task.** Whose: CR.
  - CR, Nov 30, 06:17: "we are not folowing same steps as we did for fire? did we make brute force planner to show how perfect planner performs with all info then ranges info".
  - CR, Nov 25, 13:06, the steps as she listed them: "exp with diff settings till random low reflex low? then trying some agents on grid system? then trying with sim diff agents and experimenrs? right? so all that should be standard in some way/hot swappable?"
- **F4. Easy for someone else to add a task or a player.** Whose: CR.
  - CR, Nov 25, 13:06: "easy to add new tasks, and within those tasks clear cut way ot add agents rules".

## G. What CR said that is still open

These are worries, not rules. Nothing in the timed task settles them.

- **A task can be made to say anything.** CR, Nov 24, 21:08: "wheneeve i tweak things, the reflex how many objects how good the llms, everything changes. no conlclusions drawn ... depend on the promt, the details of the task, the llm. i can always tweak anything to say anything."
- **Passing the three conditions impresses nobody.** The three conditions are CR's test of a fair task: random play scores low, the simple rule lands in the middle, the search program is clearly higher. A slide said "Seven of the eight tasks meet all three conditions". CR, Nov 30, 22:51, about that line: "u seless no one cares. the 8 and ect are changing so much im sure i could go rn tweak some things andeverything will will be compliant."
- **Is there room for this benchmark at all?** CR, Dec 1, 15:27: "what would a use ful benchmark in space even look like? diregard all my work no need bias with ehat im doing to pretend its the most useful thing to release".
- **What is the dataset for?** CR, Nov 29, 23:15: "i was talking more about what did we want dataset to research yk?" And Nov 24, 21:08: "you put too much imp on the brief. tom wrote it on one thought." She said the brief is not the source of truth, and that she was still looking for a better idea. On Nov 29 she had still used the brief as a test (Part 0, point 3). The nearest she comes to stating a purpose herself is the sentence quoted in C4, "we are trying to put pressure on thinking". The one-page purpose brief that is step 2 of `STEPS_NEW_TASKS.md` starts from that sentence.
- **Are the results being bent?** CR, Nov 30, 15:57: "wwait are you manupilating res then? snd should we do both mine an liane fir everything then?"
- **Floated that night and not settled:** many different timed tasks that all use the range rule (23:21), "flooding?" (23:08), and the website gym-anything "as inspo" (23:15).
- **Why do the models not write the search program themselves?** CR, Nov 30, 15:17: "is there a reason why llms are not just writing the brute force llms when asked?"

## What this changes in the step list (Claude's, not CR's)

- Every new idea is written as rules on one page and checked before it is built. The basis is F1 and Part 0, read by Claude.
- Tests each idea must pass on paper: A3 (a point for each thing), C1 (no short rule wins), C2 (not readable from one look), C3 (every part matters), E2 (known solvable), E6 (ways to cheat written down), and the two general lessons of Part 0.
