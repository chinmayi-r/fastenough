# What is happening

One file to open when you want to know what Claude is doing. Claude updates it every time something important happens: a helper starts or comes back, a result, a task designed or built, money spent, something that now waits on you. Newest things are at the top of each list.

Last updated: Tue Dec 8 2026, 09:10 (Eastern time). Your meeting with Tom and Liane is today at 11:00.

## Words used here

- **Task:** one game in the dataset. Example: the fire task, where a robot carries objects out of a burning room.
- **Helper:** a second copy of Claude that I start with a clean memory, to write something or to check my work. It costs no money beyond your normal Claude plan.
- **The loop:** a timer I set on myself. When it rings, I wake up and do the next step of your step list without you typing anything.
- **Grid version:** the small, fast copy of a task on a board of squares. It runs on the laptop in seconds. New tasks are tried there first.
- **Opus:** the strong, slow AI model. Calling it costs money. **Jev:** the small, fast AI model.
- **Della:** Princeton's computer cluster. It has been unreachable today.

## Right now

- **Nothing that costs money is running.** No AI model is being called.
- **One helper is writing the second round of new task designs.** It started at 08:09. It must write at most 6 designs, and each one has to pass the three objections that sank the first 20 ideas. One of the 6 is Tom's idea from Nov 10: a maze with a slow chaser. Its file will be `G:\iw-thinking-fast\results\tasks_dec08\designs_round2.md`. Not there yet.
- **The loop is on.** It wakes me every 20 to 30 minutes, or sooner when the helper comes back.

## What happens next, without asking you

Free work is no longer put to you as a yes/no. I say what I start and start it.

1. When the designs come back: a fresh helper attacks them.
2. I show you the designs that survive, side by side, with the attack.
3. I build the survivors on the grid version, one at a time, and run random play, the simple rule and the search program on each. That is free and runs on the laptop.
4. Each built task is checked against the tests in the purpose brief (`PURPOSE_BRIEF.md`).

## Waiting for you (only things I may not decide)

None of these blocks the free work above. They can wait until after 11:00.

- **May a new command cut a walk short?** Today, once the robot starts walking to an object, nothing can stop it until it arrives. Example: on the fire task the robot walks 6 seconds to the vase and a beam falls after 2 seconds; it cannot turn around. Most "react fast" ideas need this to change. Until you say, I design tasks both ways and mark which need it.
- **Installing three helper files** (a rules file, a reviewer, a shared progress file) described in `HOW_TO_GET_THE_BEHAVIOUR.md`. Not installed.
- **Publishing the joined copy** of your code and Liane's (the local branch `merge-check-dec07`) and telling Liane. Not pushed.
- **"Jev in front, Opus behind":** Tom's Oct 1 idea, promised to him on Nov 23, not run. About 5 dollars. Run it, or tell Tom it is dropped.
- **Any run on Della or with Opus** for the built tasks (step 8 of the step list). I will bring these as ONE ask with one total, not one at a time.

## New tasks: where it stands

- **No new task is built yet.**
- 20 ideas were written this morning by two helpers. A third helper attacked all 20. **None stands as written.** 7 stand if changed. 13 fall.
- The three objections that sank most of them:
  1. There is no "react fast" moment, because a walk cannot be cut short (see above).
  2. All the thinking fits in the first second, so nothing forces thinking during the game.
  3. A short rule scores close to the best player, so thinking is not needed.
- Round 2 (running now) must pass these three with numbers worked by hand.
- Files, all in `G:\iw-thinking-fast\results\tasks_dec08\`: `ideas_real_situations.md`, `ideas_structure_first.md`, `attack_on_the_ideas.md`, `research_for_task_ideas.md`.

## Done today, newest first

- **09:05. A free look at the stored Opus runs.** Question: this morning's 3-room trial showed Opus answers in two speeds, about half a second without thinking and about two and a half seconds with thinking. Do the stored 50-room runs show the same? Answer: yes when time is free (on the fire task, 13 to 18 rooms of 50 average fewer output tokens than a single thinking call needs), and no when the real clock is charged (nearly every call thought). Details in `NOTES.md`, last section.
- **08:54. The Opus trial, second try** (3 rooms of the fire task, 37 calls, 0.25 dollars). I asked Opus for a quick first pick and then a better one. It gave the same pick twice, every time. So there is no early answer to stop at. But it thought in only 19 of 37 calls.
- **08:45. The Opus trial, first try.** All 67 calls were refused by the service, because my instruction asked Opus to write out its reasoning. My mistake: I tested the key and not the instruction.
- **08:43. Purpose brief, second draft** (`PURPOSE_BRIEF.md`): ten tests an idea must pass on paper, six tests a built task must pass.
- **08:22. What to say to Tom, second version** (`G:\iw-thinking-fast\results\tasks_dec08\what_to_say_to_tom_dec08.md`), with the picture of every player on the fire task (`all_players_fire.png`). The first version had false statements; do not use it.
- **08:09. The attack on the 20 ideas.**
- **08:07. Tom's 31 asks, one status each** (`RESEARCH_SIDE.md`): 10 done, 1 dropped, 11 partly, 5 not started.
- **07:45. Lessons from the timed task, third version** (`LESSONS_FROM_TIMED_TASK.md`).
- **07:35. The register of everything you asked** (`ASKS_REGISTER.md`).
- **07:20. Your long message cut into steps** (`STEPS_NEW_TASKS.md`).

## Money spent today

- At most 0.67 dollars, all on Opus, all on the trial you approved. Counted from the token numbers the service returned.

## Where the other files are

All in `G:\iw-thinking-fast\fastenough-tasks\llm_notes\` unless a full path is given above.

- `STEPS_NEW_TASKS.md`: the step list with a dated log of every check.
- `ASKS_REGISTER.md`: every ask of yours since Dec 7.
- `NOTES.md`: every run and its numbers.
- `ASSUMPTIONS.md`: every choice I made without you, marked "decided without CR, to review".
