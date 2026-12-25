"""Thinking time for players of "people walking through the room": what the robot does while its player thinks.

`charged(search, think_ticks, mode, per, sees, check)` gives a fresh player whose every thought takes `think_ticks`.
`search` is a people_search.Search. The game itself is not changed: a thought is charged by commands the wrapper
gives ("wait"), and a command under way is still never interrupted. Built the way maze_thinking.py was repaired.

News: a pick has ended since the last plan was made (its length is now shown), or, with the roster hidden, a
person has come in. That is all that is ever revealed in this task.

The first three modes are CAREFUL thinkers: each knows how long its thought takes and plans for the moment the
thought ends. None of them is the doc's "LLM alone". The fourth is.
    "stand"         The robot stands where it is for think_ticks, in an aisle too. How often it thinks is `per`.
    "strip_only"    It thinks only while it stands on the strip, and there only when its plan is used up or there
                    is news. Elsewhere it follows its last plan, and with the plan used up or dropped it goes home
                    (people_players.idle) to think.
    "keep_walking"  With no plan to follow it is "strip_only". With a plan and news, anywhere, it puts the question
                    at once and the robot goes on with its old plan meanwhile. The question is put for the place
                    where the answer will be used: the old plan's next commands, up to the first that ends
                    think_ticks or more later in the player's middle count, are set aside as "still to do", and
                    the search plans for the state after them, in each of its guessed futures. The robot does
                    those commands, stands until the answer has come if they were done sooner, and then follows
                    the answer. News that comes during a thought waits for the next thought.
    "stale"         THE DOC'S THINKER (the task doc, idea 5: "LLM alone: its plan is for where the people were when
                    it started thinking"). It does not know that it is slow. Its plan is made from what is seen
                    when the thought begins, as if the answer came at once: for that tick, with no standing
                    counted before the first command or between commands. The robot stands think_ticks, as in
                    "stand", and then the answer is carried out as it is: a stored command is NOT checked against
                    where the people are now (only a command that is no longer legal is dropped). How often it
                    thinks is `per`, as in "stand". `sees` and `check` are not read. With no plan to follow it
                    does people_players.idle, like every player here. Added on Dec 8, 2026 after the review.
What a thought is charged for, in modes "stand" and "stale" (the other two always think once for a plan):
    per="command"   (the default) One thought before every command, as the paper's "thinker everywhere". The
                    player's own picture of itself knows this: it plans with think_ticks of standing before
                    every later command (Search.plan, pause).
    per="plan"      One thought when a new plan is made: when the plan is used up, was dropped, or there is news.
    The maze task's default is "plan", because its commands are short hops. Here a command is a whole fetch, as
    in the paper, so "command" is the paper's count. Chosen by the builder on Dec 8, 2026, to be confirmed.
What a standing thinker sees:
    sees="start"    (the default) The plan is made from what is seen when the thought begins, for the moment it
                    ends: the search is told that the robot will first stand think_ticks. What is revealed while
                    it thinks is news for the next thought.
    sees="end"      The timed task's and the maze task's rule: the plan is made from what is seen when the thought
                    ends. That hands the thinker what was revealed while it thought, free of charge.
After a thought the first command of the new plan is always given before another thought can begin, so a thinker
cannot stand thinking for ever.

Every command a careful thinker takes from a stored plan or answer is checked before it is given
(people_search.next_checked): it must be legal, and it must meet a person in no more of the guessed futures, as
they stand now, than the plan counted on, or (check="worth", the default) still be worth more than standing.
check="count" is the check without the second half, as it was until Dec 8, 2026. A plan whose next command fails
is dropped and the robot does people_players.idle: wait on the strip, or go home by a door that is clear.

Not modelled: a plan counts no thought to come except under per="command", since the player cannot know when
news will come. Thoughts are in ticks.
"""

from __future__ import annotations

from fastenough.design.people_grid import do, over
from fastenough.design.people_view import imagine, legal
from fastenough.design.people_players import idle
from fastenough.design.people_search import CHECKS, next_checked

MODES = ("stand", "strip_only", "keep_walking", "stale")
PER = ("command", "plan")
SEES = ("start", "end")


def charged(search, think_ticks, mode, per="command", sees="start", check="worth"):
    """A fresh player for one run: `search` with every thought charged `think_ticks`, in one of MODES.
    per: one of PER, read by modes "stand" and "stale". sees: one of SEES. check: one of people_search.CHECKS
    (see the top of this file)."""
    if mode not in MODES or per not in PER or sees not in SEES or check not in CHECKS:
        raise ValueError(f"mode must be one of {MODES}, per one of {PER}, sees one of {SEES}, check one of {CHECKS}")
    memory = {"line": [], "thinking": False, "known": None, "ready": None, "answer": [], "to_do": []}
    seen = lambda obs: tuple((p["id"], len(p["picks_done"])) for p in obs["people"])
    on_strip = lambda obs: obs["map"][obs["robot"][1]][obs["robot"][0]] == "S"

    def thought(obs, pause=0):
        """One standing thought. On the ask where it begins: ("wait", think_ticks). On the next ask: None, and
        memory["line"] holds the new plan."""
        if think_ticks and not memory["thinking"]:
            memory["thinking"] = True
            if sees == "start":
                memory["answer"] = search.plan(obs, after=[("wait", think_ticks)], pause=pause)
                memory["known"] = seen(obs)
            return ("wait", think_ticks)
        if sees == "end" or not think_ticks:
            memory["answer"], memory["known"] = search.plan(obs, pause=pause), seen(obs)
        memory["line"], memory["thinking"] = memory["answer"], False
        return None

    def follow(obs):
        """The next command of the plan if it passes the check; else the plan is dropped and the robot idles."""
        return next_checked(search, memory["line"], obs, check) or idle(obs)

    def plan_when_needed(obs, may_think):
        """One standing thought for a new plan when the plan is used up or there is news, if `may_think`."""
        if may_think and (memory["thinking"] or not memory["line"] or seen(obs) != memory["known"]):
            wait = thought(obs)
            if wait:
                return wait
        return follow(obs)

    def stand(obs):
        if per == "plan":
            return plan_when_needed(obs, True)
        return thought(obs, pause=think_ticks) or follow(obs)

    def strip_only(obs):
        return plan_when_needed(obs, on_strip(obs))

    def ask(obs):
        """Put the question: set the old plan's next commands aside as still to do, and plan for after them."""
        ready, s, to_do = obs["tick"] + think_ticks, imagine(obs), []
        while memory["line"] and s.t < ready and not over(s):
            to_do.append(memory["line"].pop(0))
            s = do(s, to_do[-1][0], check=False)
        first = [command for command, _ in to_do] + ([("wait", ready - s.t)] if s.t < ready else [])
        memory.update(line=[], to_do=to_do, ready=ready, known=seen(obs), answer=search.plan(obs, after=first))

    def keep_walking(obs):
        if memory["ready"] is None and memory["line"] and seen(obs) != memory["known"]:
            ask(obs)
        if memory["ready"] is not None:  # a question is out
            if memory["to_do"]:
                command = next_checked(search, memory["to_do"], obs, check)
                if command:
                    return command
                memory.update(ready=None, answer=[])  # the old plan failed the check: the answer is for another place
                return strip_only(obs)
            if obs["tick"] < memory["ready"]:
                return ("wait", memory["ready"] - obs["tick"])  # the answer has not come: stand until it does
            memory.update(line=memory["answer"], ready=None)
        if not memory["line"]:
            return strip_only(obs)
        return follow(obs)

    def stale(obs):
        """The doc's thinker: the plan is for the world as it was when the thought began, carried out afterwards."""
        if memory["thinking"]:  # the thought has ended: the answer is used as it is
            memory["line"], memory["thinking"] = memory["answer"], False
        elif per == "command" or not memory["line"] or seen(obs) != memory["known"]:
            memory["answer"], memory["known"] = search.plan(obs), seen(obs)  # no `after`: as if it came at once
            if think_ticks:
                memory["thinking"] = True
                return ("wait", think_ticks)
            memory["line"] = memory["answer"]
        if memory["line"] and legal(obs, memory["line"][0][0]):
            return memory["line"].pop(0)[0]
        memory["line"] = []
        return idle(obs)

    return {"stand": stand, "strip_only": strip_only, "keep_walking": keep_walking, "stale": stale}[mode]
