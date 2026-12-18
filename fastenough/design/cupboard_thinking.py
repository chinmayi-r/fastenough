"""Thinking time for players of the hidden cupboards: what the robot does while its player thinks. Built the
repaired way of maze_thinking.py (the review of the maze build, Dec 8, 2026).

`charged(planner, think_ticks, mode, per)` gives a fresh player whose every thought takes `think_ticks`. `planner`
maps an observation to a list of commands, for example cupboard_search.plan. The game itself is not changed: a
thought is charged by commands the wrapper gives ("wait"), and a command under way is never interrupted.

NEWS here is an opening: the set of opened cupboards is not the one the plan was made with. Every look is news,
5 to 8 times a run, where the maze task had 4 calls. A plan is one fixed order of visits made over guesses
(cupboard_search.plan), so it never counts on a later thought: in that sense the planner knows it is slow.

The three modes:
    "stand"         The robot stands where it is for think_ticks, in an aisle too. The planner is then shown the
                    world as it is when the thought ends. How often it thinks is the setting `per`, below.
    "strip_only"    It thinks only while it stands on the strip, and there only when its plan is used up or there
                    is news. A thought is as in "stand". Elsewhere it follows its last plan through every look,
                    and with the plan used up it goes home to think.
    "keep_walking"  With no plan to follow it is "strip_only". With a plan and news, anywhere, it puts the question
                    at once, and the robot goes on with its old plan meanwhile. The question is put for the state
                    in which the answer will be used: the player plays its old plan forward in its own copy of the
                    rules to the first command that ends think_ticks or more later, and the planner is shown that
                    state. The answer is taken up the first time the player is asked think_ticks or more later.
                    News that comes during a thought waits for the next thought.
What a thought is charged for, in mode "stand" (the other two modes always think once for a plan):
    per="plan"      (the default) One thought when a new plan is made: when the plan is used up, was dropped, or
                    there is news. No thought while the plan's commands are followed.
    per="command"   One thought before every command, and only the first command of each answer is used.

Every command taken from a stored plan or answer is checked before it is given (cupboard_search.next_safe): it
must be legal and must hold in the player's own copy of the rules (not caught, whichever way the cart's ties
fall). A plan or answer whose next command fails is dropped, and the robot does cupboard_cart.fall_back: go home
by a way that cannot fail or by a door it can reach; wait 2 ticks on the strip. A stored "take" from a cupboard
that turned out empty is left out and the plan goes on: that is how a plan is written.

What a walking thinker has to GUESS, a choice of the builder: its old plan may open cupboards during the thought,
and the copy of the rules cannot know what they hold. The copy supposes each closed cupboard full where its
chance of being full is one half or more (cupboard_belief.likely_filling), and the planner is shown that supposed
state. When the room showed something else, the answer was made for a world that did not come about; it is still
used, command by command, under the check above, and the next question is put at once. Under tie="random" the
copy also plays the old plan forward with one guess of the ties. Thoughts are in ticks.
"""

from __future__ import annotations

from fastenough.design.cupboard_belief import likely_filling
from fastenough.design.cupboard_cart import fall_back
from fastenough.design.cupboard_grid import do, imagine, observe, over
from fastenough.design.cupboard_search import next_safe

MODES = ("stand", "strip_only", "keep_walking")
PER = ("plan", "command")


def charged(planner, think_ticks, mode, per="plan"):
    """A fresh player for one run: `planner` with every thought charged `think_ticks`, in one of MODES.
    per: one of PER, read by mode "stand" only (see the top of this file)."""
    if mode not in MODES or per not in PER:
        raise ValueError(f"mode must be one of {MODES} and per one of {PER}")
    memory = {"line": [], "thought": False, "known": None, "ready": None, "answer": []}

    def think_first():
        """True on the ask where a standing thought begins (the caller then waits); False once it is paid for."""
        memory["thought"] = not memory["thought"] and think_ticks > 0
        return memory["thought"]

    def news(obs):
        return memory["known"] != set(obs["opened"])

    def follow(line, obs):
        """The next command of `line` if it passes the check; else the line is dropped and the robot falls back."""
        return next_safe(line, obs) or fall_back(obs)

    def plan_when_needed(obs, may_think):
        """One standing thought for a new plan when the plan is used up or there is news, if `may_think`."""
        if may_think and (news(obs) or not memory["line"]):
            if think_first():
                return ("wait", think_ticks)
            memory["line"], memory["known"] = planner(obs), set(obs["opened"])
        return follow(memory["line"], obs)

    def stand(obs):
        if per == "plan":
            return plan_when_needed(obs, True)
        if think_first():
            return ("wait", think_ticks)
        return follow(planner(obs), obs)

    def strip_only(obs):
        return plan_when_needed(obs, obs["map"][obs["robot"][1]][obs["robot"][0]] == "S")

    def foresee(obs, until):
        """What the player expects to see when a thought begun now ends: its old plan played forward in its own
        copy of the rules, with the likely filling, to the first command that ends at tick `until` or later.
        None if the copy is caught."""
        s, line = imagine(obs, likely_filling(obs)), list(memory["line"])
        while s.t < until and not over(s):
            s = do(s, follow(line, observe(s)))
        return None if s.caught else observe(s)

    def keep_walking(obs):
        def take_up():
            if memory["ready"] is not None and obs["tick"] >= memory["ready"]:  # the answer has come
                memory["line"], memory["ready"] = memory["answer"], None

        take_up()
        if memory["ready"] is None and memory["line"] and news(obs):  # the question is put; the robot walks on
            ahead = foresee(obs, obs["tick"] + think_ticks)
            memory["answer"], memory["ready"] = (planner(ahead) if ahead else []), obs["tick"] + think_ticks
            memory["known"] = set(obs["opened"])
            take_up()  # only a thought of no length is ready at once
        if memory["ready"] is None and not memory["line"]:
            return strip_only(obs)
        return follow(memory["line"], obs)  # the answer's first command is checked here like every other

    return {"stand": stand, "strip_only": strip_only, "keep_walking": keep_walking}[mode]
