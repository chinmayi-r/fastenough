"""Thinking time for players of the follower in the maze: what the robot does while its player thinks.

`charged(planner, think_ticks, mode, per)` gives a fresh player whose every thought takes `think_ticks`. `planner`
maps an observation to a list of commands, for example maze_search.plan. A player that gives one command can be
used as `lambda obs: [player(obs)]`. The game itself is not changed: a thought is charged by commands the wrapper
gives ("wait"), and a command under way is still never interrupted.

The three modes:
    "stand"         The robot stands where it is for think_ticks, in an aisle too. The planner is then shown the
                    world as it is when the thought ends (the timed task's rule: the agent decides for the state
                    it will be in when the thought ends). How often it thinks is the setting `per`, below.
    "strip_only"    It thinks only while it stands on the strip, and there only when its plan is used up or an item
                    lies on the floor that its plan did not know ("news"). A thought is as in "stand". Elsewhere
                    it follows its last plan, and with the plan used up it goes home to think.
    "keep_walking"  With no plan to follow it is "strip_only". With a plan and news, anywhere, it puts the question
                    at once, and the robot goes on with its old plan meanwhile. The question is put for the state
                    in which the answer will be used: the player plays its old plan forward in its own copy of the
                    rules (`imagine`) to the first command that ends think_ticks or more later, and the planner is
                    shown that state, with the floor as known at the question. The answer is taken up the first
                    time the player is asked think_ticks or more later. News that comes during a thought waits for
                    the next thought.
What a thought is charged for, in mode "stand" (the other two modes always think once for a plan):
    per="plan"      (the default) One thought when a new plan is made: when the plan is used up, was dropped, or
                    there is news. No thought while the plan's commands are followed.
    per="command"   One thought before every command, and only the first command of each answer is used. This was
                    the build's first behaviour.
    Why there is a choice: the paper design's player was asked about 20 times a run and thought at each ask; its
    commands were whole fetches. The search's plans here are short hops from junction to junction, 29 to 76
    commands a run (the review), so per="command" charges more thoughts than the design counted, and per="plan"
    fewer: 2 to 5 a run in rooms 0 to 2 (the fixer's count, strip_only and keep_walking; a thinker that stands in
    the aisles was caught after 2 or 3 thoughts either way). The default was chosen by the coordinator on Dec 8,
    2026, for CR to confirm.

Every command taken from a stored plan or answer is checked before it is given (maze_search.next_safe): it must be
legal and must hold in the player's own copy of the rules (maze_ties.holds: not caught, whichever way the ties
fall). A plan or answer whose next command fails is dropped, and the robot does maze_search.fall_back: go home by
a way that cannot fail or by a door it can reach, or flee, as the simple rule does; wait 2 ticks on the strip.
With no plan to follow, every mode does the same.

Not modelled: the copy of the rules knows no call to come, and under tie="random" it plays the old plan forward
with one guess of the ties. So the state the answer was made for can differ from the state it is used in; the
check above is what stops a stale answer. Thoughts are in ticks and do not grow with a room's time_scale.

Counted, for maze_report's csv (the second review of Dec 8, "must fix" 6): the player that `charged` gives carries
`counts`, a dict (maze_search.new_counts). thoughts: questions put to the planner, each charged think_ticks (a
standing thought that the follower or the end of the run cuts short is not counted: no question was put).
plans_dropped: a plan or answer whose next command failed the check. fall_back_commands: commands that did not
come from a plan (maze_search.fall_back). The player's own forward play in `foresee` is not counted. Counting
changes no command.

per="plan" is this task's default and per="command" is the falling object's default (bench_thinking.Stand). The
second review, "must fix" 8: neither default is changed; maze_report prints a row for each way.
"""

from __future__ import annotations

from fastenough.design.maze_grid import do, imagine, observe, over
from fastenough.design.maze_search import fall_back, follow as counted_follow, new_counts, next_safe

MODES = ("stand", "strip_only", "keep_walking")
PER = ("plan", "command")


def charged(planner, think_ticks, mode, per="plan"):
    """A fresh player for one run: `planner` with every thought charged `think_ticks`, in one of MODES.
    per: one of PER, read by mode "stand" only (see the top of this file)."""
    if mode not in MODES or per not in PER:
        raise ValueError(f"mode must be one of {MODES} and per one of {PER}")
    memory = {"line": [], "thought": False, "known": set(), "ready": None, "answer": []}
    counts = new_counts()

    def think(obs):
        """One thought: the planner's answer to `obs`, or [] when there is nothing to show it. Counted."""
        counts["thoughts"] += 1
        return planner(obs) if obs else []

    def think_first():
        """True on the ask where a standing thought begins (the caller then waits); False once it is paid for."""
        memory["thought"] = not memory["thought"] and think_ticks > 0
        return memory["thought"]

    def follow(line, obs):
        """The next command of `line` if it passes the check; else the line is dropped and the robot falls back."""
        return counted_follow(line, obs, counts)

    def plan_when_needed(obs, may_think):
        """One standing thought for a new plan when the plan is used up or there is news, if `may_think`."""
        news = any(k not in memory["known"] for k in obs["items"])
        if may_think and (news or not memory["line"]):
            if think_first():
                return ("wait", think_ticks)
            memory["line"], memory["known"] = think(obs), set(obs["items"])
        return follow(memory["line"], obs)

    def stand(obs):
        if per == "plan":
            return plan_when_needed(obs, True)
        if think_first():
            return ("wait", think_ticks)
        return follow(think(obs), obs)

    def strip_only(obs):
        return plan_when_needed(obs, obs["map"][obs["robot"][1]][obs["robot"][0]] == "S")

    def foresee(obs, until):
        """What the player expects to see when a thought begun now ends: its old plan played forward in its own
        copy of the rules to the first command that ends at tick `until` or later. None if the copy is caught."""
        s, line = imagine(obs), list(memory["line"])
        while s.t < until and not over(s):
            now = observe(s)
            s = do(s, next_safe(line, now) or fall_back(now))  # as `follow`, in the copy: not counted
        seen = observe(s)  # the copy holds no call to come and nothing banked before: both are put back
        return None if s.caught else {**seen, "calls_left": obs["calls_left"], "banked": obs["banked"] + seen["banked"]}

    def keep_walking(obs):
        def take_up():
            if memory["ready"] is not None and obs["tick"] >= memory["ready"]:  # the answer has come
                memory["line"], memory["ready"] = memory["answer"], None

        take_up()
        news = any(k not in memory["known"] for k in obs["items"])
        if memory["ready"] is None and memory["line"] and news:  # the question is put; the robot walks on
            ahead = foresee(obs, obs["tick"] + think_ticks)
            memory["answer"], memory["ready"] = think(ahead), obs["tick"] + think_ticks
            memory["known"] = set(obs["items"])
            take_up()  # only a thought of no length is ready at once
        if memory["ready"] is None and not memory["line"]:
            return strip_only(obs)
        return follow(memory["line"], obs)  # the answer's first command is checked here like every other

    player = {"stand": stand, "strip_only": strip_only, "keep_walking": keep_walking}[mode]
    player.counts, player.per = counts, (per if mode == "stand" else "plan")  # read by maze_report; no command reads them
    return player
