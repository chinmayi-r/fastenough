# The research side: what Tom asked, where it stands, and Claude's opinions

Written Dec 8, 2026, by Claude. Step 1c of `STEPS_NEW_TASKS.md`.

CR's asks, Dec 8: "what about the research? what about anything other that do all aks that tom wanted like anytime planner? what to do for that? lit review?" And: "do you have opninions and why on what should and shoudnt be sone? explain." And: "should we snap and try one of them which on if so?"

## Where the facts come from

- A helper that had seen none of the chat read the notes on all 13 recorded meetings, the open questions, the list of work done and the earlier-papers notes. Its file is `G:\iw-thinking-fast\results\tasks_dec08\toms_asks_status_and_options.md`: every ask with a quote and a date, where each stands with the file that shows it, and two to four options for each open one. It ranks nothing.
- This file adds Claude's opinions, which CR asked for. Each is marked as an opinion and gives its reason. They are not decisions.

## Words

- **Anytime thinker:** a thinker that can be stopped at any moment and still hands over its best answer so far.
- **Simple rule:** a player that never thinks. **Search program:** a player that tries many orders of actions.
- **Opus:** the strong, slow AI model, about 3 seconds an answer. **Jev:** a small fast one, about 0.2 seconds.
- **Written program:** code Opus writes before the run, which then plays alone. Liane's method.
- **Router or gate:** a rule that decides during the run whether to act fast or stop and think.
- **RRARA:** a published method where a simple rule acts at once and an AI model checks each action in the background.

## Tom's 31 asks, in three piles

**Done, or dropped by agreement (13).** The literature review. Asta. The benchmark runs. Simple baselines. "Just ask a strong model", which failed as he predicted. Programs in place of plans, a first try. Slides at every meeting. The weekly meeting. HAZARD put aside. One hazard in the lab's own simulator, which is the fire task. Opus at hypothetical thinking times, done by Liane on 6 tasks. The RRARA baseline in its first version. A task where a poor strategy survives and a better one exists: the fire task has that shape.

**Partly done (9).** Joining CR's code with Liane's: joined on the laptop only. The plot of thinking time against score with its best edge: curves exist, the one picture of all agents does not. Reading on anytime thinkers: a note exists, three classic papers were not opened. More tasks, and mixed ones: 11 built, Liane built the mixed three. A look at what the written program does. A fast part with a slow part behind: built with the simple rule in front, not with Jev in front. A safe agent now and a program written in the background. A problem setting. Jev: tried as the main thinker only.

**Not started (9).** An anytime thinker made from an AI model: nothing with a model yet. A hypothesis: none chosen. Standalone code he can pass on: nothing sent. Whether a router is easier to learn than a planner. Whether the written program is "the end of the story". What a real robot should do. The second version of RRARA. The lab's onboarding checklist. The written IW paper.

## Claude's opinions, with reasons

**Do now. Free.**

1. **One picture with every player as a point: real seconds a decision against score on the real clock.** Reason: it is Tom's Nov 23 question word for word, "What is the Pareto frontier of that plot?", and every number for it is already stored. Example for fire: simple rule at 0 seconds scores 0.60, the written program at about 0 seconds 0.70 to 0.83, Opus at 3.3 seconds 0.41. It can be shown at 11:00.
2. **Read CR's kept written program for the fire task and say in plain words what it does.** Reason: Tom asked directly on Nov 23, "Did you take a look at the program and what it does?", and it has not been answered. About an hour.
3. **Bring Tom two short lists at 11:00.** The four meanings of "optimal" for an anytime thinker, for him to choose one. And one sentence each for the candidate hypotheses. Reason: he asked for both on Nov 23, and both are his or CR's choice, not Claude's.

**Do. About 1 dollar. Approved by CR, waiting for the Della login.**

4. **The stop-early trial with Opus on 3 rooms.** Reason: it is CR's Dec 1 idea, Tom called it "worth trying", and it is the only ask on his Dec 1 list that nobody has touched with an AI model. Earlier papers did it only on other models and never on a robot task.

**Needs CR's word.**

5. **Standalone code.** Publish the joined copy as a new branch of CR's own, and tell Liane. Reason: it is the first and most concrete item on Tom's Dec 1 list and costs nothing.

**Not now, with the reason.**

6. **Router against planner, how fast each learns.** Liane's routers gained 0.03 at most on the present tasks. The question needs a task where the written program is badly wrong first, and that task is hers to design.
7. **Jev in front with Opus thinking behind, about 5 dollars.** With the simple rule in front and Opus behind, the score stayed pinned to the simple rule (0.628 on fire against 0.598). On the timed task Jev's own thinking added nothing (0.650 against 0.641 for always taking the first option). So there is no sign yet that a model in front helps.
8. **The second version of RRARA.** It needs weights its authors did not publish. Saying "we stopped at version 1 and why" is honest and enough.
9. **Opus at more hypothetical thinking times on the timed task, about 17 dollars.** Liane has that curve on 6 tasks and checked it against the real clock.
10. **A chain of open models that share what they know.** It needs training and Della's graphics cards. The 1 dollar trial says whether it is needed.
11. **What a real robot should do.** Nothing is measured and no test is proposed. It is a conversation with Tom, not a run.

## On "lit review?"

A general new review is not needed: the notes hold about 120 papers, plus 55 sources from today's search on task design. Three specific gaps matter:

- **Three classic papers on anytime thinkers were never opened.** They matter for Tom's reading question. They need the PDFs.
- **One paper may contradict Liane's result.** Ge 2026, "Make Code as Policy Great Again", is described by Asta as finding programs written beforehand worse than reasoning during the run. It must be opened before the written-program result is told to Tom as settled.
- **Asta's 23 new papers were read as one line each.**

## One thing from today that touches the hypothesis

The helper that invented task ideas from structure wrote: "The two ideas where I expect a pre-written program to fail both rest on words. I looked for a structure that defeats a program without language and did not find one I could defend." Put as a sentence that could be proved wrong: a written program fails only where the run brings something that was outside everything it was prepared for. This is one helper's reading, not a result. It is a candidate for the list in point 3.

## Tom's own task idea, which had been lost

On Nov 10 Tom described a task: a hard maze with "a slow-moving enemy that like is kind of chasing you", where a poor strategy survives and a better one exists. It was never built and was not in the idea pool. It is added to the pool of new ideas as number 21.
