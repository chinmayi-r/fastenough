# The research side: what Tom asked, where it stands, and what could be done

Second version, Dec 8, 2026, by Claude. Step 1c of `STEPS_NEW_TASKS.md`. A helper that had seen none of the chat checked the first version and found: one ask counted twice and one left out, four asks in the wrong pile, numbers without a source, one promised ask dismissed unfairly, no plain answer to "which one", and "not now" written as rulings. This version answers those.

## CR's three questions, answered first

1. **"what about the research? ... do all aks that tom wanted like anytime planner? what to do for that?"** Tom asked for 31 things over 13 meetings. 5 are not started, 11 are partly done. They are listed below with what could be done for each. For the anytime planner alone there are four possible steps, two of them free.
2. **"should we snap and try one of them which on if so?"** Claude's opinion: yes, one. **The trial where Opus posts a first pick and then improves it, 3 rooms, about 1 dollar.** CR approved it on Dec 8 ("Yes, 1 dollar trial"). It is built and waits for the Della login. Reason: it is her own Dec 1 idea, Tom said "this is a good idea. Worth trying, I think", and no AI model has been tried on this ask at all.
3. **"lit review?"** Claude's opinion: no new general review, but five exact gaps, listed near the end. Whether that is enough is CR's and Tom's call.

## Words

- **Anytime planner:** a thinker that can be stopped at any moment and still hands over its best answer so far.
- **Simple rule:** a player that never thinks: fetch the most valuable item, go home. **Search program:** a player that tries many orders of actions and keeps the best.
- **Opus:** the strong, slow AI model. **Jev:** a small fast AI model, about 0.14 seconds an answer.
- **Written program:** code Opus writes before the run, which then plays alone. Liane's method.
- **Router or gate:** a rule that decides during the run whether to act fast or stop and think.
- **RRARA:** a published method. A simple rule acts at once, and an AI model checks each action in the background.
- **The fire task:** fire spreads while the robot saves items. **The timed task:** items gain value and then spoil, each on its own clock.
- **Della:** Princeton's shared computer, where Opus is run.
- **Score:** the share of the items' value saved, from 0 to 1, averaged over 50 rooms.

## Where the facts come from

- A helper read the notes on all recorded meetings and wrote `G:\iw-thinking-fast\results\tasks_dec08\toms_asks_status_and_options.md`. It numbers Tom's asks T1 to T31, gives his words and the date for each, where each stands and the file that shows it, and options for the open ones. The statuses below are its statuses.
- That file rests on notes that CR has not checked, and Liane's numbers in it are second-hand.

## Tom's 31 asks, one status each

**Done (10), with what is still missing.**
- T1, a literature review. T4, check that the benchmark runs. T12, programs in place of plans, as a first try. T13, slides at every meeting. T18, a weekly meeting. T20, one hazard in the lab's own simulator: the fire task.
- T3, the paper search tool Asta: three searches on Dec 7. None of the papers it found was opened.
- T5, simple baselines and send him the results: the runs are done. Whether the results were sent is not in the notes.
- T6, "simply ask Claude or Codex": done for Claude, and it failed as he predicted (Opus at its real speed scores 0.376 on fire, below the simple rule's 0.598). Codex was never run.
- T28, Opus at hypothetical thinking times: done by Liane on 6 tasks. On CR's timed task only two points exist.

**Dropped by agreement (1).** T19, put HAZARD aside, Nov 17. His "return to it maybe with about a week's worth of time" has not happened.

**Partly done (11).**
- T8, a fast model acts while a slow one reasons ahead: built with the simple rule in front, not with a model in front.
- T10, a safe agent now, a program written in the background, then a switch: the pieces exist apart.
- T11, the RRARA baseline: the first version is built. The second was never built, and the email to its authors was never started.
- T14, a task where a poor strategy survives and a better one exists: the fire task has that shape. His own example, a maze with a slow chaser, was never built.
- T15, join CR's code and Liane's: joined on the laptop only. Liane has not been asked where it should land.
- T16, decide on a problem setting: the setting is fixed. The question it answers is not.
- T17, Jev as the fast part: Jev was tried as the main thinker only.
- T22, the plot of thinking time against score with its best edge: curves exist, the one picture of all players does not.
- T23, reading on anytime planners: a note exists. Three classic papers were not opened.
- T24, more tasks and mixed tasks: 11 built. Liane built the three mixed ones.
- T25, look at what the written program does: 33 programs were searched for cheating. No plain description of what CR's kept program does.

**Not started (5).**
- T7, an anytime planner made from an AI model. T21, a hypothesis. T26, what a real robot should do. T29, standalone code he can pass on. T30, whether a router is easier to learn than a planner.

**Not a thing to tick (1).** T2, "make it your own". One piece that is CR's own: her three conditions for a fair task, which the search found stated in no benchmark paper.

**Unknown (2).** T9, the lab's onboarding checklist: not in the notes. T27, the IW paper: the talk deck was made on Nov 30; the written paper is not in the notes.

**Liane's side (1).** T31, whether the written program is "the end of the story".

## The brief's four asks, from September

- A map of score over preparation and time during the run: CR's runs change only the time. Liane has two amounts of preparation on 10 tasks.
- The floor, meaning thinking that preparation cannot replace: not seen on any task.
- A gate, against a perfect gate: Liane built routers. The best gains 0.03 at most.
- Five baselines: three exist. The learned gate over one solver was never built.

## What could be done, ask by ask. Proposals for CR and Tom, not rulings.

**The anytime planner (T7). Four possible steps.**
- **Opus posts a first pick, then improves it.** Example of what Opus would write: "PICK: B", a line of reasoning, "PICK: C", "FINAL: C". About 1 dollar for 3 rooms, about 8 for 50. Approved, waiting for Della. Claude's pick for "try one now".
- **Free: measure how far Opus is from anytime, from stored numbers.** A first rough figure exists: about 0.2 in score. It rests on a comparison the notes call rough.
- **Free: read the best moment to stop off the stored table** of the search program on the timed task.
- **A fast model reads a slow open model's unfinished thoughts.** Tom's own Oct 1 idea, and a published one. Earlier estimate: 4.6 to 8 dollars in an imitated form without training; a full form needs open models on Della. Not started.

**What "best possible" means for an anytime planner (T23).** Free: bring the four meanings from the note to Tom and let him choose. The four: the best program that fits the machine; the smallest extra time against a thinker that knew its deadline; the best moment to stop; the area under the curve of quality against time. Also: open the three classic papers once the PDFs are at hand.

**The plot with its best edge (T22).** Free: one picture, every player a point, real seconds a decision against score. "Best edge" is what Tom called the Pareto frontier: the players that no other player beats on both speed and score. Example for fire, with sources: the simple rule, 0 seconds, 0.598 (CR's run); CR's kept written program, about 0 seconds, 0.685; Liane's five writes of the program, 0.70 to 0.83 (her file, second-hand); Opus at its real speed, 0.376 at about 3 seconds in CR's run and 0.409 at 3.3 seconds in Liane's. Not every stored number was checked against its row file.

**The floor (the brief; T31).** Three options, none run. A written program for the timed task, five writes, about 8 dollars: the timed task is the only one that hides when clocks end. Changing the amount of preparation. Free: play stored fire programs in a room with a changed rule.

**A hypothesis (T21).** Free: one sentence for each candidate, each with the result that would prove it wrong, for Tom. One candidate is CR's own Nov 23 question: which property of a task moves the point where thinking stops paying. Another came from a helper today: a written program fails only where the run brings something it was never prepared for, for example a rule given in words on the day.

**Standalone code (T29, T15).** Free, but it needs the install script corrected and the tests run on the joined copy. Three ways: publish the joined copy as a new branch of CR's own; send what is public now; or ask Liane first where it should land. Which one is CR's call.

**Jev in front, Opus thinking behind (T8, T17). This was promised.** Tom named it on Oct 1 as the thing to try first. On Nov 23 he said "I was imagining Jev would be doing the reflex", and CR answered that it was next. It was not built. About 5 dollars.
- For: Jev alone beats the simple rule on fire, 0.681 against 0.598. So Jev in front starts from a better place than the simple rule in front.
- Against: with the simple rule in front and Opus behind, fire scored 0.628. On the timed task Jev scored 0.650, level with a player that always takes the first option, 0.641.
- Claude's first version called this "not now". That was a dismissal without the work shown. It is a promised ask: either it is done, or dropping it is said to Tom.

**Router against planner (T30).** Liane's routers gained 0.03 at most on the present tasks, and a model asked live was the worst router. For: Tom asked it directly on Dec 1. Against: a router can only pay where the written program is badly wrong, and no present task is like that. Liane named that task as her next step.

**RRARA, second version (T11).** It needs weights its authors did not publish. Three ways: build it with guessed weights; finish the first version on the timed task; or stop at the first version and tell Tom why. Tom's word is needed.

**More Opus points on the timed task, about 17 dollars for three thinking times** (Claude's Dec 7 estimate). For: the timed task is the one that hides its clock ends, and it has only two Opus points. Against: Liane has the same curve on 6 tasks.

**What a real robot should do (T26).** Nothing measured. A conversation with Tom.

**Free write-ups of what is already measured.** Liane's routers against a perfect gate. The three ways of mixing a fast part and a slow part that already have numbers.

## "Lit review?" The exact gaps

- Three classic papers on anytime planners were never opened. They matter for Tom's reading question.
- One paper may contradict Liane's result: Ge 2026, "Make Code as Policy Great Again". Asta describes it as finding programs written beforehand worse than reasoning during the run. To be opened before the written-program result is told to Tom as settled.
- Five papers Asta found that touch open asks were read as one line each.
- One paper on letting a model choose its own mode was read as an abstract only. Two papers on the floor would not open.
- Any number from a paper is to be checked against the PDF before it is quoted to Tom.

## Tom's own task idea, which had been lost

On Nov 10 Tom described a hard maze with "a slow-moving enemy that like is kind of chasing you". It was never built and was in nobody's list. Claude has put it into the pool of new task ideas. Whether it stays there is CR's call.
