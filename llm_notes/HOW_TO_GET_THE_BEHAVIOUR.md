# How to get the behaviour CR wants from the AI

Written Dec 8, 2026, by Claude. Step 1b of `STEPS_NEW_TASKS.md`.

CR's asks, Dec 8: "how did ppl make sure ai behaved the way they wanted? skills? monitering? he;p me make sure to get the behaviour i want. how should my messages be framed? how should yours?" And: "suggestion to me to give better instructions: to yoursef how to frame tasks to youself better look up methods if you memery for it just simple".

## Where this comes from

- A helper that had seen none of the chat read the official documentation of Claude Code, the program this chat runs in, and Anthropic's guide on writing instructions. It did not answer from memory. It gave a web address for each claim.
- Claude did not open those addresses itself. Three things the helper could not confirm are listed at the end.
- No paper on building datasets with AI helpers was looked up. This file covers the tools and the instruction guide only.

## Words

- **CLAUDE.md:** a text file of standing instructions that every chat in the project folder reads when it starts. CR's is at `G:\iw-thinking-fast\CLAUDE.md`.
- **Memory:** notes Claude keeps between chats. Example: the note that says every message is written for someone who has forgotten everything.
- **Skill:** a saved set of instructions for one kind of work. A chat loads it when the work matches. Example: a skill "new task" holding the checks every task idea must pass.
- **Helper** (the documentation says subagent): a second copy of Claude that starts with an empty head. It knows only what it is handed.
- **Hook:** a small command the program itself runs at a fixed moment. Example: every time CR sends a message.
- **Compaction:** when a chat gets too long, the program replaces the early part with a summary. Rules said only in chat can be lost there.

## 1. What the documentation says, in short

- **An instruction is followed most of the time, not every time.** The documentation's words about a line in CLAUDE.md: it "works most of the time, not every time". Writing "IMPORTANT" does not fix that.
- **Only a hook runs every time,** because the program runs it, not Claude.
- **What survives compaction:** CLAUDE.md, memory, skills already used, and the output of a hook set to fire after compaction. **What does not:** anything said only in chat. Their words: "Add conversation-only instructions to CLAUDE.md to make them persist."
- **CLAUDE.md should stay short.** Files over 200 lines "reduce adherence".
- **A helper sees none of the chat.** So whatever it must check against has to be pasted into its job, word for word.
- **A reviewer told to find problems always finds some.** The documentation says to tell it to skip style.
- **Proof, not claims.** "'All tests pass' on its own tells you very little." Ask for the command that was run and what it printed.
- **After two failed corrections, start a fresh chat with a better first message** instead of a third correction.
- **No tool was found that cuts a long message into asks and ticks them off.** The register of asks made on Dec 8 is our own device.

## 2. Claude's mistakes with CR since Dec 7, and what would have caught each

1. **Proposed 17 dollars of Opus runs that Liane had already done.** Caught by: a rule to read what exists before proposing anything.
2. **Tables of short labels and unexplained words, several times, after having been told.** Caught by: a short rules file that the program reads back into the chat after every compaction, so the rule cannot fade.
3. **Dropped asks.** "New tasks" had to be asked four times, "what do I say to Tom" four times. Caught by: starting every reply with her asks as a numbered list, and the register of asks.
4. **Wrote a step list from one message, without reading the night the timed task was designed.** Caught by: the same read-first rule.
5. **Overruled a reviewer by quoting one sentence.** Caught by: a rule that a reviewer's finding is answered with evidence or accepted.
6. **Set the unbuilt tasks aside, against what she had told the other chat.** Caught by: one progress file that all three chats read first.
7. **Wrote lessons that said more than her words.** Caught by: the fresh reviewer. This one worked.
8. **Wrote clock times without checking the clock, twice.** Caught by: the proof rule.
9. **Started five helpers at once without asking what that costs.** Caught by: a cap stated in the rules.

## 3. Suggestions for CR's messages

These are suggestions. Her fast messages carry everything needed; the loss happens when Claude reads them.

- **One ask per line.** Numbers help but are not needed. Example, her message of Dec 8, 07:21, as lines:
  1. Explain the limited search again: which task, with an example.
  2. Do the rest of the idea doc, one by one.
  3. Check each against a purpose brief you write.
  4. For each: is it a repeat? If so, is it worth it anyway?
  5. Give me new ideas: maze, complexity, levels.
  6. Extract lessons from when I made the timed task.
  7. First turn all this into steps.
- **Name the thing.** "The timed task" lands better than "this".
- **Say what done looks like, once.** Example: "done means three numbers on 50 rooms".
- **Say the limit.** Example: "free only" or "up to 5 dollars".
- **Give the reason for a rule once.** The documentation's own example: saying why works better than a bare "never".
- **Put the deadline first when there is one.** Example: "meeting at 11".
- **Keep quoting the line you object to.** She already does this, and it is the clearest signal Claude gets.
- **When Claude has failed twice on the same thing, a new chat with the rule in the first message beats a third correction.**

## 4. Rules for Claude's messages, and for the jobs it gives helpers

Messages to CR:
- Start by listing her asks as numbers. Answer each, or say plainly which one is not done.
- Define each special word before using it. One example with a named task for every explanation.
- Show the proof: the command and what it printed, or the file and line.
- Before sending, the documentation's test: would a person with no background follow this?
- End with what the message does badly.

Jobs for helpers:
- Her exact words, pasted in.
- The files to read, by full path.
- What done looks like.
- For a reviewer: find what was skipped, glossed over or overstated. Skip style.

## 5. Three things that could be installed. None is installed.

They change how the program behaves in CR's project folder, so they wait for her yes.

- **A rules file, read back in after every compaction.** A file `G:\iw-thinking-fast\RULES.md` of about ten lines, and a hook that prints it into the chat after each compaction. A second hook adds one line to every message she sends: "list every ask, answer each one". This is the only way found to make a rule hold every time.
  - Draft of the file:
    1. List each separate ask in her message as a numbered line. Answer each one or say why not.
    2. Write for a reader who has forgotten everything. Define each special word. One example with a named task.
    3. Before any plan or proposal, read what exists: the register of asks, the what-next notes, and what she said the last time this kind of work was done.
    4. Nothing is called done until the proof is shown.
    5. Free work only without her yes. No more than two helpers at once without asking.
- **A reviewer that every chat can call by name.** A file `G:\iw-thinking-fast\.claude\agents\reviewer.md`. It may only read files. It gets her words and the result, and reports gaps.
- **One progress file for all three chats.** The register of asks, `ASKS_REGISTER.md`, already plays this part for this chat. The other two chats would be told to read it first.

Not proposed: changing `CLAUDE.md`. It is CR's file.

## 6. Going on while she sleeps

- In use since Dec 8: Claude wakes itself after each message and does the next step. It needs this chat to stay open and the laptop to stay on.
- The documentation also describes a way to state a goal that a second model checks after every turn, and scheduled jobs that run on the laptop at set times. Neither is set up.
- The documentation's advice for unattended work: put a cap on turns or on spending, and have a person approve the result at the end.

## What the helper could not confirm

- The exact file format for custom commands.
- The full pages on memory and on hooks: too long to read completely.
- Where this desktop program keeps its setting for a standing reply format.
