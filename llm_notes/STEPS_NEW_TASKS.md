# Steps: the tasks of the dataset, one by one

Written Dec 8, 2026, 07:20. Rewritten 07:26 after the first fresh-eyes check (see the Log at the end). This file is the checklist. A step is ticked only when its result has been shown to CR in a message.

## Who and what, for a reader who has forgotten everything

- **CR** is Chinmayi, the student whose project this is. **Claude** is the AI assistant writing this file. **Tom** is the advisor. **Liane** is the researcher who builds tasks alongside CR.
- **The dataset** is a set of simulated tasks for a robot in a lab room. In each one the robot carries items to a safe strip while something goes wrong. The point: the room keeps changing while the robot thinks.
- **A room** is one random layout of a task. Results are averages over 50 rooms.
- **The score** is the share of the items' value that got saved, from 0 to 1.
- **Three players** are used to judge a task:
  - **random play**, which picks actions by chance;
  - **the simple rule**, which never thinks: fetch the most valuable item, go home. The code calls it the reflex;
  - **the search program**, which tries many orders of actions before each move and keeps the best order. The code calls it the planner.
- **The three conditions** are CR's test that a task is fair. Random play scores 0.25 or less. The simple rule lands in the middle. The search program scores at least 0.15 above the simple rule. The three scores are "the three numbers".
- **The grid version** is the same task on a grid of squares, without the 3D room. It plays in seconds and gives the same scores.
- **Rules on one page** is a plain description of a task: what is in the room, what changes over time, what costs what.
- **The idea doc** is CR's and Liane's Google Doc of 14 task ideas, numbered 1 to 14. Ideas 1, 2, 3, 4 and 10 are built. That is why the list below skips those numbers.
- **The timed task** is the task CR calls "the time delay task": items gain value and then spoil, each on its own clock.
- **The HAZARD chat** is CR's other chat with Claude, which plans and sends jobs. **This chat** is the one that writes the code.
- **Della** is Princeton's shared computer. Runs on 50 rooms go there and need CR's yes.
- **A helper** is a second copy of Claude that has seen none of this chat.
- **`ASSUMPTIONS.md`** is the project file where every choice made without CR is written down for her to review.

## The 11 tasks that are built, one line each

- **fire** (CR's, idea 1): fire spreads; items in fire lose value; the robot loses health in fire.
- **timed** (CR's, idea 3): items gain value, then spoil, each on its own clock whose end is shown only as a range.
- **alarm** (Liane's, idea 4): fire, plus an alarm at a time not known at the start; 30 ticks later the only door shuts.
- **glass** (Liane's, idea 10): fire, plus pieces on the floor that cost health to step on; the robot can go round, sweep, or step.
- **wind** (Liane's, part of idea 2): the fire spreads faster downwind, and the wind turns once at a hidden time.
- **flood** (Liane's, part of idea 2): fire, plus water from a leak; water slows the robot, spoils items and stops fire.
- **people** (Liane's): fire, plus one person worth a lot who is slow to help up and slow to walk with.
- **extinguisher** (Liane's, part of idea 2): fire, plus an extinguisher with 3 sprays.
- **combo** (Liane's): alarm, glass and people at once.
- **burst** (Liane's): the fire task until a pipe bursts at a hidden time; from then on it is the flood task.
- **lockdown** (Liane's): the fire task, but in half the rooms an alarm the robot was never told about.

## CR's message of Dec 8, cut into its asks (her words)

1. "in every task? in one task? if so which task? when explaining always egs pls."
2. "only one? thats nothig. cant you do the rest of the idea doc one by one?"
3. "it makes sense looking at a breif you write about the purpose of the whole thing, think about the others going to use it."
4. "is it repetative adding nothing new? if so is it valuable in any other way that makes it worth the effort of making it by us and them for making an alsg for it?"
5. "last time remeber everything was ofshoot of fire so we creted a new task? can any of them if removed can we create a heavily new task?"
6. "i think we need to figure out more tasks, different levels of difficulties. including tasks that require both thinking and fast reaction) maze? complexity? ideas please."
7. "if we make a new task, is it vaguely related to does it apply in real world."
8. "read your own past chat and hazard past chat for all the back and forth i did when making the time delay task. then tell me extract general lessons from what i watn in terms of makes sense of plot, makes sense for robot to actually making a thinking slow thinking fast task subjectively and objectively."
9. "please first convert all of thie above into chunks of steps. because i am worried. 1. youll miss doing somethig, 2. will gloss over something cause you put effort into something else. so linst everythings with examples and specific tasks you are talking boaut if any. then executing them only some every message."
10. "is there any way for you to start new message yourself if i all asleep insted of me needed to go contantly yes yes?"
11. Follow-up: "is this is simple from scratch form printed as if ive forgotten? in the conditions i listed above, iwant you to critique batch by batch is your exectution of what i told you to do going along well. maybe spawn an agent to do that in parallel with fresh context"
12. Dec 8, 07:35: "but also we started a bunch of research didnt we on any time planners and stuff? do you have opninions and why on what should and shoudnt be sone? explain."
13. Dec 8, 07:35: "look up other methods or papers where datasets were made. how did ppl make sure ai behaved the way they wanted? skills? monitering? he;p me make sure to get the behaviour i want. how should my messages be framed? how should yours?"

## Three places where Claude is guessing what CR meant

Claude goes on with the reading marked "taken" so that CR does not have to answer. She can overrule any of them.

- **"can any of them if removed can we create a heavily new task?"** Two readings. (a) Take a built task out of the dataset to make room for a new one. (b) Take the fire out of a task and see whether what is left is a new task of its own. Example of (b): the alarm task without fire is "a door that shuts at an unknown time". **Taken: both.** Step 3 answers (b) for each task and lays out (a) at the end.
- **"different levels of difficulties".** Two readings. (a) Each task in an easy, a middle and a hard setting. (b) Some tasks that are easy and some that are hard. **Taken: both.** Step 5 looks for ideas at different levels; step 7 gives each kept task three settings.
- **Are the 11 built tasks to be checked, or only the new ideas?** Her words "can any of them if removed" point at the built ones. **Taken: yes, checked,** in step 3, kept short.

## Rules for every step

- **One batch is one message.** A batch is one step, or one task of a step.
- Every explanation carries an example with a named task.
- Money: none. No AI model is run. On the laptop only code tests and trials on 3 rooms, plugged in, under 20 minutes. Runs on 50 rooms go to Della and need CR's yes.
- A choice made without CR is written in `ASSUMPTIONS.md` as "decided without CR, to review".
- Claude takes no task out of the dataset. It lays out the case; CR decides.
- No ranking of ideas. The work is shown.
- **The check after every batch.** While Claude prepares the next batch, a helper gets CR's asks word for word, this file, and the batch's result. It answers: was anything she asked skipped or glossed over; was her list of conditions applied (the brief, repeat or new, worth the effort for us and for the people who would write an algorithm for it, real world); is everything in plain from-scratch words with an example and a named task. Its findings go into the next message to CR as they are, and into the Log below with what was fixed.
- Every message is written for a reader who has forgotten everything.
- **No yes/no for free work** (CR, Dec 8, 09:00: "i thought i said provent the constant yes yes yes"). Claude says in one line what it starts and starts it. It asks only for: money, a Della run, taking a task out, a branch that is not CR's own, the vault, sending a message. Several paid things are brought as one ask with one total.
- **`WHAT_IS_HAPPENING.md` is updated in every batch** (CR, Dec 8, 09:00: "will i get updats on what happenng in a md log or somehitng everytie everythin imp happens?"). It says what is running now, what waits on CR, what was done today, where new tasks stand, and the money spent.
- **`ASKS_REGISTER.md` is read at the start of every batch.** It holds every ask of CR's since Dec 7 with repeats merged. A new message of hers is cut into asks and entered there before any work starts.

## The checks every task and every idea goes through

Used in steps 3, 4 and 5. Each answer is a full sentence with an example.

- **(a) What it is.** For an idea: what the idea doc says, word for word.
- **(b) The story.** Would a robot in a home or a lab meet this? Does the reason things change make sense? Example of a story that fails: an item that loses value for no stated reason.
- **(c) Repeat or new.** Is it an existing task with one change? Example: a slippery patch slows walking, and the flood task already slows walking in water.
- **(d) If it is a repeat, is it worth it anyway?** For us to build, and for someone else to write an algorithm for. Example of a repeat worth keeping: one that breaks programs written for the original task.
- **(e) Fast and slow.** Does it need both a quick reaction and slow thinking? Where exactly? Example: in the alarm task the quick part is leaving when the alarm sounds, and the slow part is deciding beforehand how far from the door to go.
- **(f) Real world.** One sentence on where a real robot would face it.
- **(g) Against the brief.** The yes-or-no tests written in step 2.
- **(h) Against the lessons.** The 23 lessons of `LESSONS_FROM_TIMED_TASK.md`. Six of them are tests on paper, done before anything is built:
  - no one plain rule wins (lesson 8). Example: with melt and plain items, "melting things first" won.
  - the future cannot be read from one look (lesson 9);
  - every part changes the best play (lesson 10);
  - a room is known to be solvable (lesson 13);
  - the simple rule is not made weak on purpose, and the search program sees no more than an agent (lesson 16);
  - the ways to cheat are written down (lesson 17).
- **(i) The attack.** A helper that has seen none of this chat gets the idea's rules on paper and tries to break them: find the one plain rule that wins, the part that never matters, the way to cheat. This stands in for the questions CR asked on the night of Nov 29.

## The steps

- [x] **Step 0. CR's two direct questions.** (asks 1, 10) Answered in the message of Dec 8, 07:25.
  - The limit on the search program was tried on one task only, the timed task. Example: in a room with 8 items the search looks at about 1,500 situations before each move; stopped after about 8 it finds only plain plans such as "fetch the best item, go home". Scores on 50 rooms: simple rule 0.562, search stopped after about 8 situations 0.690, full search 0.890.
  - Messages without her yes: set up. After each message Claude wakes itself and does the next batch. It stops when she writes "stop".

- [x] **Step 1. Lessons from making the timed task.** (ask 8) Third version, after two checks by helpers. The second helper's verdict: good enough to build on as a record of her words and the numbers. The earlier status line follows. First version shown Dec 8, 07:33: 23 lessons in `llm_notes/LESSONS_FROM_TIMED_TASK.md`. **Not finished:** the fresh helper found faults (Log). To be rewritten.
  - Read every message CR typed from Nov 24 to Dec 1 in every chat of this project. They are collected in `G:\iw-thinking-fast\results\next_step_dec07\raw\cr_messages_nov24_dec01.txt`: 147 messages. The dates are Claude's guess at when the task was made; widened if her messages point earlier.
  - CR, Dec 8, 07:30: "wait where is the part where there used to be ment ect and we changes to ferment bake ect?" That part is the night of Nov 29 to 30, when melt was dropped and bake and ferment were chosen. It must be the centre of this step. Its records: her messages of Nov 30, 04:05 to 06:36 UTC, in the collected file; `NOTES.md` entry "Nov 30 (01:40)"; `PLAN.md` section 12.1, "How we got there, in her questions"; and `TIMED_ITEMS_SPEC.md`, which holds the rule in maths and the checklist of 32 things the task has to fulfil, written on her order "make a checklist of every nitpicky objecctives this task has to fulfilll".
  - **Finish line:** a list of lessons under her four headings (the story makes sense; it makes sense for a robot; it really needs slow thinking and fast reaction; by feel and by numbers). Every lesson has a dated quote of hers and an example from the timed task. The message says how many of the 147 messages were about the task.

- [x] **Step T. What to say to Tom at 11:00 on Dec 8.** Shown Dec 8: `G:\iw-thinking-fast
esults	asks_dec08\what_to_say_to_tom_dec08.md` and the picture `all_players_fire.png`. A fact-check by a helper is running. Due by 10:15. Asked four times since Dec 7 and missing from this list until `ASKS_REGISTER.md` was made.
  - **Finish line:** a plain list CR can say out loud in five minutes: what was done since Dec 1, by her and by Liane; the one new finding from earlier papers (five benchmarks with a real clock came out in Oct and Nov 2026); what she is doing next (the tasks, with the checks); the questions for Tom. Every line traceable to a file.

- [x] **Step 1b. How to get the behaviour CR wants from the AI.** (ask 13) Shown Dec 8: `llm_notes/HOW_TO_GET_THE_BEHAVIOUR.md`. Open: CR's yes or no to installing the rules file, the reviewer and the reminder. No dataset paper was looked up; said so in the file. Placed here because it changes how every later step is done.
  - Look up how people who built datasets and benchmarks with AI helpers kept the AI on track, and what Claude's own tools offer for it. Three tools CR named or hinted at: a **skill**, which is a saved set of instructions that every chat loads for one kind of work (example: one called "new task" that holds the checks (a) to (i)); **monitoring**, which is a second AI or an automatic check that reads each result before CR does (example: the fresh helper used since this morning); and standing instructions in the project's `CLAUDE.md` file.
  - Then two short guides. How CR's messages can be framed so that less is misread. Example: one ask per line, with the task named. How Claude's messages should be framed. Example: the answer first, then one example with a named task.
  - **Finish line:** sources named, with what each one did and whether it was read in full; a list of the mistakes Claude made with CR in this chat since Dec 7, each matched to the practice that would have caught it; a proposed text for a skill and for `CLAUDE.md`, shown to CR and not installed without her yes, because `CLAUDE.md` is her file.

- [x] **Step 1c. The research side: every ask of Tom's, where it stands, and what to do.** Shown Dec 8: `llm_notes/RESEARCH_SIDE.md` on top of the helper's file. (ask 12, and CR Dec 8: "what about the research? what about anything other that do all aks that tom wanted like anytime planner? what to do for that? lit review?") A helper started Dec 8 lists every ask from the 13 meetings, its status and the options: `G:\iw-thinking-fast
esults	asks_dec08	oms_asks_status_and_options.md`. Claude's opinions come on top of that, marked as opinions. CR asked for opinions here, so they are given, each marked as an opinion with the reasoning shown.
  - The threads started so far: a thinker that can be stopped early ("anytime"), tried on the timed task with the search program; whether preparation before the run can replace thinking during it; whether a switch between fast and slow pays; what makes a task a fair test. They are laid out in `G:\iw-thinking-fast\what-next\Open questions.md`.
  - **Finish line:** for each thread, what Claude thinks should be done, what should not, and why, with the evidence from the runs and the earlier papers; and how each thread ties to the dataset work in steps 2 to 7, or does not.

- [x] **Step 2. The purpose brief, one page.** (ask 3) Draft shown Dec 8: `llm_notes/PURPOSE_BRIEF.md`, six yes-or-no tests. Not yet read by CR. A helper is checking it.
  - What the dataset is for. Who will use it. Example user: a student in another lab who has a method that decides when to think and wants to test it. What that person needs from a task. What makes a task worth adding.
  - **Finish line:** saved as `llm_notes/PURPOSE_BRIEF.md`; ends in 4 to 6 yes-or-no tests; gives one example of a task that passes and one that fails. CR corrects it when she reads it; until then it is marked "not yet read by CR".

- [ ] **Step 3. The 11 built tasks against the checks.** (asks 4, 5) Kept short: three messages.
  - Batch 3a: fire, timed, alarm, glass. Batch 3b: wind, flood, people, extinguisher. Batch 3c: combo, burst, lockdown.
  - **Finish line for each task:** checks (b) to (h), each a full sentence with an example; a plain "fire with one change: yes or no"; and one sentence on what is left if the fire is taken out.
  - Not in this step: the case for taking tasks out. That comes in step 6, after the new ideas exist.
  - [x] 3a (Dec 8: against the 16 tests of the brief; checked by Claude on three claims only, not by a second helper) [ ] 3b [ ] 3c

- [ ] **Step 4. The idea doc, one idea per message.** (asks 2, 4, 7) **Changed Dec 8 on CR's word:** "the tasks in the doc, please note and treat them as just suggestions now." The doc's ideas are no longer a list to work through. They go into the same pool as the new ideas of step 5 and are checked there. This step is closed as a separate step.
  - The ideas not built, by their number in the doc. The examples are Claude's own, to show what is meant; the doc's wording is quoted when each idea has its turn.
    - 5, people walking through the room. Example: a person crosses the robot's path while it carries an item.
    - 6, an object about to fall off a counter. Example: a cup near the edge that will drop unless the robot gets there first.
    - 7, a person waiting. Example: someone waits for an item, and their waiting counts against the score. Liane's people task is near this.
    - 8, a delicate object in hand. Half built: it plays on the grid version only, and five rule choices are open (TODO_ALL_TASKS.md section 11.3). Example: a full cup that spills if carried fast.
    - 9, a slippery patch. Example: a wet spot where fast walking fails.
    - 11, a complicated path with a deadline. Example: a maze-like room and a door that closes.
    - 12, part of the room hidden. Example: the robot cannot see behind the partition until it goes there.
    - 13, no second try. Example: an action that cannot be undone, such as a door that locks behind the robot.
    - 14, a fixed number of AI calls. Example: the robot may ask the slow model only five times in a run.
    - Two leftovers written in the doc under built tasks: "two ways out" under idea 2, and "a closing door" under idea 4.
  - What is already known and must be carried in: "two ways out" was tried on Nov 22 and came in just under the line, +0.14 where the third condition asks for +0.15 (`NOTES.md` line 2377, `DESIGN.md` line 754). The same note calls ideas 8 and 14 "changes of the timed task".
  - **For each idea, one message:** checks (a) to (h).
  - **Nothing is built in this step.** Changed Dec 8 after CR asked which order is better and whether nothing was learned from the night melt was dropped. Lesson 20: the design is attacked on paper first. Each idea gets its rules on one page, checks (a) to (h), and the attack (i).
  - **Finish line for each idea:** the rules on one page, the answers to (a) to (h), what the attack found, and what was changed because of it.
  - **After the last idea:** one message with all ideas side by side, so that repeats show. Building is step 7.
  - [ ] 5 [ ] 6 [ ] 7 [ ] 8 [ ] 9 [ ] 11 [ ] 12 [ ] 13 [ ] 14 [ ] two ways out [ ] closing door

- [ ] **Step 4b. Build the doc's own ideas on the grid version, under a looser bar.** (register entry 20) Reopened Dec 8, 09:40, on CR's words: "wiat tho if they are truly irrelevent disregard, but basially whatever restrictions given, make them a bit looser for ideas llreasy in doc. i dont mean the quantitative stuff on how good a benchmark task is like random low planner high reflex middle ect, i mean is this good to implement ocnditions. dont implement blindly tho"
  - **Looser, for ideas already in the doc only:** the paper tests on whether an idea is good to implement do not block the build. They are written down as information. Example: the doc's task 9, the slippery patch, has no fast moment of its own and "needs a clock from tasks 1 to 7" in the doc's own words. Under the round-2 tests it would be dropped. Under this bar it is built on the fire room.
  - **Kept:** the three numeric conditions (random play low, simple rule in the middle, search program clearly higher), measured on the built grid version.
  - **Not blindly, for each idea:** (1) rules on one page with every setting named, from the doc's own wording; (2) one line on which pressure from the doc's list it adds; (3) "irrelevant" only if it adds nothing, with the reason told to CR; (4) built as new files with tests; (5) reviewed by a fresh helper; (6) a 3-room trial; (7) the 50-room runs asked for once, for all ideas together.
  - **Finish line for each idea:** the rules page, the built grid version with passing tests, the review's findings, the 3-room trial, and the three conditions marked "not measured yet" until the sweep.
  - **Where each idea stands, Dec 8, 09:46.** Scores are fair simple rule, best short rule, search program, from the paper helpers' calculators on small rooms (`results/tasks_dec08/doc_ideas_A.md` and `doc_ideas_B.md`). The kept numeric condition is the search program at least 0.15 above the simple rule.
    - [ ] **11, maze:** builder started 09:34. On paper 0.52, 0.59, 0.76.
    - [ ] **6, falling object:** builder started 09:46. As the doc words it a short rule saves everything (0.83, 1.00, 1.00), because the robot takes the flask before it tips. With one change (the flask is in use and can only be caught as it tips): 0.59, 0.73, 0.77 on 40 draws. Both versions are built, as a switch. It needs no walk cut short: the robot stands by the bench.
    - [ ] **5, people walking:** next, after the maze builder returns, because it uses the maze's code. With six people 0.69, 0.78, 0.88. With four it is easy for everyone (0.84, 0.88, 0.94).
    - [ ] **12, part of the room hidden:** after 5, as a setting over a task with a clock. Alone: 0.59, 0.76, 0.80; the short rule is close, as the doc says ("thinking cannot replace looking").
    - [ ] **9, slippery patch:** held for now, not dropped. On paper the search program is 0.11 above the simple rule (0.79, 0.87, 0.90, mean of 7 settings), under the 0.15 that CR kept. It needs a clock chosen by CR. Built after 6 and the maze are reviewed, at the setting where the paper gap was widest and with the others reported.
    - [ ] **13, no second try:** a switch on a task, not a task. One-way doors on timed items: 0.49, 0.65, 0.73; the same room with ordinary doors 0.51, 0.69, 0.75. The switch changes little. Built as a switch after the tasks above.
    - [ ] **7, a person waiting:** held, with the reason. On paper the search program is 0.04 above the simple rule (0.47, 0.48, 0.51) and random play is at 0.20. That fails the numbers CR kept. The helper calls it "melt, on legs": a waiting person is an item whose value only falls. Not removed; CR decides.
    - [ ] **8, delicate object:** on the grid already. Choosing the speed adds 0.04 with 3 cups. Four rule choices are CR's.
    - [x] **a closing door:** covered by the built alarm task (and lockdown, combo). Nothing to build.
    - [ ] **two ways out:** the Nov 22 trial used a room whose back was split in two, so it was two rooms and not two exits (helper's reading of `gate.py`, not run). Liane's layout "two" is the real one. The grid version has no layout setting yet, so a small code change is needed before the search program can be played there.
    - **14, a fixed number of model calls:** a rule on the player; tried on the timed task.

- [ ] **Step 5. New ideas, with the doc's ideas as suggestions among them.** (asks 5, 6, 7, and CR Dec 8: "make new subagent. please get me new ideas.") Two helpers with fresh eyes started Dec 8: one starts from real situations a helper robot meets, one from what forces thinking during the run according to earlier papers. Ten ideas each, in `G:\iw-thinking-fast
esults	asks_dec08\`.
  - Starts from CR's words: maze, complexity, levels of difficulty, tasks that need both thinking and fast reaction.
  - **Finish line:** at least 8 ideas. At least one is a maze: for example a room of corridors where the short way gets cut off by fire, so the robot must replan at once or have thought of a second way beforehand. At least one is about complexity: for example items that must be fetched in an order, like a key before a locked box. The ideas sit at different levels of difficulty. Each idea has a drawn example room and checks (b) to (h). No ranking. CR picks.

- [ ] **Step 6. The case for taking tasks out.** (ask 5) One message.
  - **Finish line:** for each built task that step 3 found to be fire with one change, what would be lost and what would be gained by replacing it with a named new idea from steps 4 and 5. CR decides.

- [ ] **Step 7. Levels, and building what CR picks.** (asks 6, 2)
  - Building: the grid version with tests, and the three numbers on 3 rooms on the laptop, for the ideas that came through steps 4 and 5. The order is CR's pick; if she has not picked, the order of the idea doc.
  - Each kept task and each new task in an easy, a middle and a hard setting. Example: fire with 4, 8 and 12 items, or fire that spreads slower and faster.
  - **Finish line:** the three numbers for each task at each level, on 3 rooms on the laptop; a list of the 50-room runs that wait for CR's yes, with how long each takes.

- [ ] **Step 8. For every task, what was done for fire, and Liane's experiments on top.** (register entry 4) Missing from this list until `ASKS_REGISTER.md` was made.
  - CR, Dec 7: "can you replicate every slide for every task in the google doc?" and "then liane stuff on top to". Example: fire has scores for the small fast model Jev, for the strong slow model Opus at a pretended speed and at its real speed, and for a written program; Liane added a curve of score against thinking time.
  - Needs AI model runs, so money and CR's yes. Before any price: the list is cut to what a reader of the dataset needs, because CR called the earlier 130 to 190 dollar proposals "bloated".
  - **Finish line:** for each task, which of these pieces exist, which are worth running and why, the cost from a 3-room trial, and CR's yes or no.

- [ ] **Step 9. One page on the whole dataset.** Not asked by CR. Only if she wants it.

## Log

- Dec 8, 07:20. File written.
- Dec 8, 07:25. Step 0 answered in a message to CR.
- Dec 8, 07:27. First check by a helper, on this file. It found: asks 1 and 10 had no step; no step had a finish line; three guesses about CR's meaning were not flagged; the checks on ideas left out the brief, the lessons and "worth the effort"; a forgotten reader would not know about 30 words and 7 task names; new ideas came after the case for removals; building came before CR had seen the ideas side by side; step 8 and the review of the built tasks were not clearly asked; earlier findings on "two ways out" and ideas 8 and 14 were not carried in.
- Dec 8, 07:26. Fixed in this rewrite: step 0 added; a finish line on every step; the three guesses flagged with the reading taken; the checks listed once as (a) to (h); a word list and one line per task; the case for removals moved after the new ideas; step 8 marked as not asked; the earlier findings carried in. **Not changed, against the helper's advice:** each idea of step 4 is still built as it passes, because CR wrote "only one? thats nothig. cant you do the rest of the idea doc one by one?" in answer to an offer to build one task. The rule for when an idea is not built is now written out.
- Dec 8, 07:31. CR asked where the night was when melt was dropped for bake and ferment, why it was not in this list, and which order is better. It was not in the list because the list was written before the history was read. Step 1 done: 147 messages read, 23 lessons. Step 4 changed: nothing is built until every idea has been attacked on paper and shown side by side. The earlier line "Not changed, against the helper's advice" is withdrawn: the helper was right.
- Dec 8, 07:32. CR added asks 12 and 13. Steps 1b and 1c added, before step 2.
- Dec 8, 07:35. `ASKS_REGISTER.md` made from every message CR typed since Dec 7 in both chats. It showed two asks missing from this list: what to say to Tom (asked four times) and the fire pieces plus Liane's experiments for every task (asked twice). Added as step T and step 8.
- Dec 8, 07:35. The helper's check of the lessons. All 26 quotes and their times are exact. Faults: (1) six lessons say more than CR's words (5, 7, 8, 18, 20, 22), and two facts are wrong (lesson 6: the limit is 2.8 times the normal time, not what was shown; lesson 20: Claude proposed melt, bake and plain, and the other kinds were put off, not cut by her). (2) "By feel" is not covered: section D is all numbers. (3) The melt story cannot be retold from the file, and her key message of Nov 30, 01:36 is missing. (4) Eleven things she said about what a task should be are in no lesson, among them "robot has to do a series of task while tending to something decaying" and that random play must score low. (5) The fast side has no numbers, though they exist: on the timed task the model Jev scored 0.650 against 0.641 for always taking the first option. (6) About 20 words are unexplained and 8 lessons have no example. (7) Lessons are not marked as CR's, Claude's or Liane's. Step 1 is un-ticked until the file is rewritten.
- Dec 8, 07:41. CR: the doc's tasks are suggestions now; new ideas wanted from a new helper; the research asks of Tom must not be dropped; suggestions wanted on how she instructs and how Claude frames tasks, looked up, not from memory. Four helpers started: two for ideas, one for Tom's asks, one for the instructions question (step 1b). The lessons file is in its second version; its second check is not done.
- Dec 8, 07:44. Step 1b shown to CR. A helper read the official documentation; Claude did not open the links itself. Nine of Claude's mistakes since Dec 7 matched to the practice that would have caught each. Three things proposed for installing, none installed. Not checked by a second helper yet.
- Dec 8, 07:45. Second check of the lessons. Every quote and number checked was exact. Faults: four lessons still marked as CR's that are Claude's readings (A2, B5, C3, E4); two results that cut against the timed task missing (planning once at the start is the best way from 1 second up; a second range-only search scores 0.917, so one checklist point is just missed); Part 0 incomplete. All fixed in a third version. Step 1 ticked.
- Dec 8, 07:46. CR asked for research to inform the ideas, who builds them, and which of Tom's research asks to try now. A fifth helper started on how others choose and grade such tasks. Register entries 17 to 19.
- Dec 8, 07:56. Step 5: the two idea helpers are back, ten ideas each, in `G:\iw-thinking-fast
esults	asks_dec08\ideas_real_situations.md` and `ideas_structure_first.md`. Shown to CR side by side, not ranked. A third helper is attacking all 20 on paper (`attack_on_the_ideas.md`). Step 5 stays open until the attack and the research for the ideas are in. Also back: `toms_asks_status_and_options.md` (step 1c), not yet shown to CR.
- Dec 8, 08:04. Step 1c shown to CR: Tom's 31 asks in three piles (13 done or dropped by agreement, 9 partly, 9 not started), and Claude's opinions with reasons, marked as opinions. Tom's Nov 10 task idea, a maze with a slow chaser, had been lost; added to the idea pool as number 21. The research helper for task ideas is back: 22 task patterns from about 55 sources, in `results/tasks_dec08/research_for_task_ideas.md`.
- Dec 8, 08:07. The check of step 1c. Faults: T11 counted twice and T2 left out; T14, T9, T27 and T31 in the wrong pile; numbers without a source (0.70 to 0.83, 3.3 seconds, 17 dollars); "Jev in front, Opus behind" dismissed although Tom named it first on Oct 1 and CR promised it on Nov 23, and Jev alone scores 0.681 on fire against 0.598; no plain answer to "which one"; the "not now" list read as rulings; the brief's four asks, the floor options and two free anytime options left out. Rewritten as a second version: one status per ask (10 done, 1 dropped, 11 partly, 5 not started, 1 not to tick, 2 unknown, 1 Liane's), her three questions answered first, every "not now" turned into a proposal with for and against.
- Dec 8, 08:09. The attack on the 20 ideas is back (`results/tasks_dec08/attack_on_the_ideas.md`). None stands as written: 7 stand if changed, 13 fall. Three objections cover most of them: the fast moment needs a walk to be cut short, and today a command is never interrupted; all the thinking fits in the first second; a short rule comes close once the simple rule is fair. The 20 are about 12 distinct ideas. A second round started: one helper writes at most 6 designs that must pass those three tests with hand-worked numbers, one of them Tom's maze with a slow chaser (`designs_round2.md`). Open for CR: whether a walk may be cut short in the simulator.
- Dec 8, 08:15. Step T shown to CR, with the picture of every player on the fire task made from stored numbers (Tom's Nov 23 ask). A helper is fact-checking both against the notes and Liane's file.
- Dec 8, 08:22. The fact-check of step T. Every number in the picture matched its source. Wrong or too strong in the talk list: "nothing that thinks during the run beats a written program" (the search program with its clock on scores 0.822 and beats it; Jev ties it, 0.681 against 0.685); "the best edge is one point"; "all stored results agree again" (true only in the joined copy; the 3D room's own tests were not run on it); "it runs on 3 rooms today" (not sent, Della login failed); "none of them has" about the five benchmarks (read as summary pages only; one prepares a fast model between games, two state fairness conditions); the hypothesis credited to CR was Tom's Nov 23 idea, and the other candidate is already weakened by Liane's result (the fire program on unseen water loses 0.02). The picture left out the search program and drew the checked-behind players at the wrong place. Both rewritten: second versions in `results/tasks_dec08/`, sent to CR.
- Dec 8, 08:38. Step 2: the purpose brief drafted from CR's own sentences, with six yes-or-no tests and three worked cases (melt fails, the timed task mostly passes, burst in between). Shown to CR; a helper is checking it. Also today: CR asked where to get a working Opus key for the laptop; three ways named; the Opus trial waits on that or on Della.
- Dec 8, 08:43. The check of the purpose brief. Every quote of CR's was exact, but: four of the six tests could be passed by anything (4, 5, 6) or failed by everything (3); levels of difficulty, "both thinking and fast reaction", real world, and "worth the effort of making it by us and them" were not turned into tests; the 0.25 and 0.15 were Claude's proposal accepted by CR on Nov 23, and CR called passing them "u seless no one cares"; "rooms kept back" and "settings fixed" are Liane's; the timed task fails the thinking-again test once thinking is charged (planning once 0.805 against 0.619 and 0.731 at 2 s); the best short rule tried is 0.641, not 0.626; burst loses 0.01, and a program written for burst scores 0.844. Rewritten as a second draft: ten paper tests (P1 to P10) and six built tests (B1 to B6), each with whose it is, and four worked cases.
- Dec 8, 09:00. CR: "i thought i said provent the constant yes yes yes" and asked for a log file. Two rules added under "Rules for every step". `WHAT_IS_HAPPENING.md` made. The stored Opus runs were looked at for free (`NOTES.md`, last section).
- Dec 8, 09:05. Round 2 of designs back (`designs_round2.md`): three written and tested with a calculator script, one stands (the follower in the maze, Tom's Nov 10 idea), two fell to a short rule. A fresh helper is attacking the one that stands.
- Dec 8, 09:17. CR: "is there nothing in ideas doc that can be done?" The doc's unbuilt ideas had never been tested one by one. Two helpers started: ideas 6, 9, 13, 8 (`doc_ideas_A.md`) and 5, 7, 12, a closing door, two ways out (`doc_ideas_B.md`). Step 4 is in effect reopened as paper work.
- Dec 8, 09:28. Step 3, batch 3a back (`results/tasks_dec08/built_tasks_against_tests_3a.md`): fire, timed, alarm, glass against the 16 tests. All four fail P10 (no easy, middle, hard settings named) and B5 (nobody has played a task by hand). B3 (thinking again beats planning once) can be judged on the timed task only, where it fails; no plan-once player is stored for the other three. Alarm's B2 flips with the search program used. Glass has no fast moment of its own. The helper found three faults in the purpose brief; Claude opened the notes, found the helper right, and corrected the brief: 0.731 needs a walk cut short (0.653 without), both Opus timed numbers are as reported, and CR's own search program passes wind (0.746 against 0.505). Claude added the "fire with one change" and "without the fire" lines to the file. Not checked by a second helper.
- Dec 8, 09:31. The attack on round 2 is back (`results/tasks_dec08/attack_on_round2.md`). The follower in the maze: stands if changed. The gap between short rules and the search program survived on ten and on 16 fresh rooms of one maze (about 0.09 to 0.15). The fast moment does not hold: a thinker that keeps walking while it thinks loses nothing at 3 s. An unwritten tie rule moves the simple rule from 0.46 to 0.77 on the example room. Nine changes asked for. The two dropped designs were dropped for sound reasons. The helper was cut off after writing its file by the app's message that the monthly Fable limit was hit; no further helpers are started until CR has seen that. Next: Claude builds the maze on the grid version itself, with switches for CR's three choices.
- Dec 8, 09:40. CR loosened the bar for ideas already in the doc and said not to build blindly. Step 4b added. The two helpers on the doc's ideas were told: do not drop an idea on the fast-moment or first-second tests, write complete buildable rules, finish in 15 minutes.
- Dec 8, 09:46. Both paper helpers on the doc's ideas are back (`doc_ideas_A.md`: 6, 9, 13, 8; `doc_ideas_B.md`: 5, 7, 12, a closing door, two ways out). Each idea has rules on one page with every setting named. Not checked by a second helper. Decisions under CR's looser bar are in step 4b: 6 is being built; 5 and 12 follow on the maze's code; 9 and 7 are held because their paper numbers miss the numeric condition CR kept; 13 is a switch; a closing door is covered by alarm. The helpers' scripts and the doc's text are copied to `results/tasks_dec08/`.
- Dec 8, 10:08. Step 4b, task 11: the maze's grid version is back from its builder (`fastenough/design/maze_*.py`, 24 tests pass, run again by Claude). It reproduces the paper example. On rooms 0 to 2 no gap showed between a fixed simple rule (0.795) and the search program at width 40 (0.821); the standing 3-second thinker and the keep-walking thinker were caught in 3 of 3. Three rooms, not a result. The builder changed the fair simple rule's clock check after seeing the example room and says so. A reviewer helper is checking the build (`results/tasks_dec08/review_maze_build.md`). Committed as not reviewed.
- Dec 8, 10:15. Step 4b, task 6: the falling object's grid version is back from its builder (`fastenough/design/bench_*.py`, 25 tests pass, run again by Claude). It reproduces the paper example. Rooms 0 to 2, flasks catchable only as they tip: random 0.001, built simple rule 0.269, fair simple rule 0.583, short rule 0.683, search 0.680 (every question) and 0.749 (every 2 s), foresight 0.821, plan once 0.576; a 3-second search scores 0.182 standing and 0.523 keeping going. As the doc words the idea every player scores 0.88 to 1.00. The builder says the search is not yet a fair top player. Three rooms, not a result. A reviewer helper is checking the build (`results/tasks_dec08/review_bench_build.md`). Committed as not reviewed.
- Dec 8, 10:31. The review of the maze build (`results/tasks_dec08/review_maze_build.md`). Rules sound, no leak, 24 tests pass and the paper numbers reproduce. "No gap" at cart speed 6 ticks is the setting: the ceiling is 11 of 13 and the simple rule reaches 10 or 11; widths 150, 400 and 1,500 found nothing better. At 5 ticks on rooms 0 to 2 the search has 27 of 39 against 18 for the fair simple rule. The keep-walking thinker is broken (acts on a stale answer); under random ties the search trusts one guess and was caught in room 2. Ten must-fix items; a fixer helper is applying them, forbidden to tune on scores. The builders' 29 and 27 own choices are in `BUILDER_CHOICES_DEC08.md` (A133).
- Dec 8, 10:34. The review of the falling-object build (`results/tasks_dec08/review_bench_build.md`). Rules sound, 25 tests pass, paper numbers exact. Claude's 10:15 line "the fast side looks real" was wrong: "fetch" stands and grabs by itself, so a player that thinks once for 10 s scores 0.548 against 0.576 with no thinking time; the slow players in the builder's report did not know they were slow. If the player must grab itself, 0.2 s always catches and 0.6 s never. Two flasks tipping together: 5 rooms of 50. The search is not shown to beat the short rule (0.683 against 0.680 to 0.777, one room carries it). Nine must-fix items; three choices are CR's (which version, whether fetch may grab by itself, whether two-flask moments are made common). A fixer helper applies the nine and adds a switch for each choice, no default changed.
- Dec 8, 10:55. CR: "Yes, run them" to the one ask for 50-room grid runs of the maze and the falling object on the laptop (about 1.5 hours, free, on mains). Not started yet: each run waits for its repair helper and passing tests. Measured rooms 100 to 149. Also today: a new version of the slide deck made on CR's word in `results/slides_dec08_mine` (ten slides, no names or dates).
- Dec 8, 11:00. The falling-object repair is back and committed (7e5da36): the review's nine items, three switches (`auto_grab`, `pair_overlap`, `take_early`), 35 tests pass (run again by Claude), no default changed, 126 games recorded before the edits replay command for command. The fixer's own 11 choices are in its report; the main one: two flasks count as tipping together when their wobbles start within 3 ticks, not 10, because from 4 ticks apart both can still be caught. Not reviewed a second time. On CR's yes the 50-room runs started at 11:00 on the laptop: rooms 100 to 149, four settings, outputs in `fastenough/design/results/bench_rooms_100/`.
- Dec 8, 11:03. The falling-object task on rooms 100 to 149 of the grid version (`NOTES.md`, last section; outputs in `fastenough/design/results/bench_rooms_100/`). With the player giving the grab itself: random 0.003, fair simple rule 0.541, short rule 0.634, search 0.719, foresight 0.861; search minus fair simple rule +0.178 (+0.146 to +0.213); thinking again minus plan once +0.259; a 3-second thinker catches 0 of 250 flasks. With the grab happening by itself a slow thinker loses nothing. As the doc words it every player scores 0.81 to 1.00. Not yet: a second review, the 3D simulator, other thinking times.
- Dec 8, 11:06. The maze repair is back and committed (40843a4): the review's ten items, 36 tests pass (run again by Claude). New file `maze_ties.py`: a command "holds" if the robot is not caught under any way the ties can fall and a way home still exists. The follower's random draws are now counted by step, so earlier random-tie numbers do not reproduce; fixed-tie numbers on the example room still do. The repair helper warns that the search is weak under random ties (room 2: 6 of 13 against 11 for the simple rule). Not reviewed a second time. On CR's yes the 50-room runs started: rooms 100 to 149, cart at 5, 6, 7, 8 ticks a cell, ties random and NESW, plus no cart; outputs in `fastenough/design/results/maze_rooms_100/`.
