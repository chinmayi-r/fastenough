"""Thinking time for players of the follower in the maze: what the robot does while its player thinks.

`charged(planner, think_ticks, mode)` gives a fresh player whose every thought takes `think_ticks`. `planner` maps
an observation to a list of commands, for example maze_search.plan. A player that gives one command can be used
as `lambda obs: [player(obs)]`. The game itself is not changed: a thought is charged by commands the wrapper
gives ("wait"), and a command under way is still never interrupted.

The three modes:
    "stand"         Before every command the robot stands where it is for think_ticks, in an aisle too. The
                    planner is then shown the world as it is when the thought ends, and its first command is done
                    (the timed task's rule: the agent decides for the state it will be in when the thought ends).
    "strip_only"    It thinks only while it stands on the strip, and there only when its plan is used up or an item
                    lies on the floor that its plan did not know ("news"). A thought is as in "stand". Elsewhere
                    it follows its last plan, and with the plan used up it goes home to think.
    "keep_walking"  With no plan to follow it is "strip_only". With a plan and news, anywhere, it puts the question
                    at once with what it sees at that moment, and the robot goes on with its old plan meanwhile.
                    The answer is taken up the first time the player is asked think_ticks or more later. It was
                    worked out for the place and tick of the question, so it is stale by think_ticks or more.
                    Commands at its start that the old plan has done meanwhile are not done again, and commands
                    that may no longer be given are skipped. News that comes during a thought waits for the next.
With no plan to follow, every mode does maze_players.idle: wait 2 ticks on the strip, go home from anywhere else.

Not modelled: a thinker that predicts where it will be when its answer arrives and plans from there. The attack's
own background thinker planned from the true state at the moment the answer was due, which a real one cannot see.
"""

from __future__ import annotations

from fastenough.design.maze_players import idle
from fastenough.design.maze_search import next_legal

MODES = ("stand", "strip_only", "keep_walking")


def charged(planner, think_ticks, mode):
    """A fresh player for one run: `planner` with every thought charged `think_ticks`, in one of MODES."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    memory = {"line": [], "thought": False, "known": set(), "ready": None, "answer": [], "since": []}

    def think_first():
        """True on the ask where a standing thought begins (the caller then waits); False once it is paid for."""
        memory["thought"] = not memory["thought"] and think_ticks > 0
        return memory["thought"]

    def stand(obs):
        if think_first():
            return ("wait", think_ticks)
        return next_legal(planner(obs), obs) or idle(obs)

    def strip_only(obs):
        on_strip = obs["map"][obs["robot"][1]][obs["robot"][0]] == "S"
        news = any(k not in memory["known"] for k in obs["items"])
        if on_strip and (news or not memory["line"]):
            if think_first():
                return ("wait", think_ticks)
            memory["line"], memory["known"] = planner(obs), set(obs["items"])
        return next_legal(memory["line"], obs) or idle(obs)

    def keep_walking(obs):
        news = any(k not in memory["known"] for k in obs["items"])
        if memory["ready"] is None and memory["line"] and news:  # the question is put; the robot walks on
            memory["answer"], memory["ready"] = planner(obs), obs["tick"] + think_ticks
            memory["since"], memory["known"] = [], set(obs["items"])
        if memory["ready"] is not None and obs["tick"] >= memory["ready"]:  # the answer has come
            answer, done, same = memory["answer"], memory["since"], 0
            while same < min(len(answer), len(done)) and answer[same] == done[same]:
                same += 1  # the answer begins with commands the old plan has done meanwhile: not done again
            memory["line"], memory["ready"] = answer[same:], None
        if memory["ready"] is None and not memory["line"]:
            return strip_only(obs)
        command = next_legal(memory["line"], obs) or idle(obs)
        memory["since"].append(command)
        return command

    return {"stand": stand, "strip_only": strip_only, "keep_walking": keep_walking}[mode]
