"""Players of the bench task (idea 6) that think once, and the charge for thinking time.

  plan_once_then_fair_simple(width, think_ticks)   thinks at the first question only, then follows its line, then
                                                   the fair simple rule
  charged(player, think_ticks, mode, per)   the same player, made to pay for its thinking in ticks of the run

What is dropped is counted, and bench_report prints the counts in its rows (the second review of Dec 8, 2026, "must
fix" 10). Each player made here carries whole numbers for one game: `thoughts`; `dropped` (Stand: answers that
could no longer be given when the thought was done); `skipped` (PlanOnce, KeepGoing, StandOncePerList: commands of
a list that could no longer be given when their turn came, a trip home with an empty bag among them). A list that
a new list replaces is not counted as skipped. Counting changes no command.

What a standing thought is charged for (the second review, "must fix" 8): this task's default is once for every
COMMAND (Stand). The maze's default is once for every PLAN (maze_thinking, per="plan"). Neither default is
changed; charged(..., "stand", per="plan") is the maze's way here (StandOncePerList), and bench_report prints a
row for each way. No player in this file ever tries a blind grab: see bench_plan.py and bench_slow.py.
"""

from __future__ import annotations

from fastenough.design.bench_grid import FLASK, THERE, advance, legal, room_from
from fastenough.design.bench_plan import best_plan
from fastenough.design.bench_players import fair_simple
from fastenough.design.bench_search import guess, usable


def cut_short(obs: dict, last) -> bool:
    """With cut_walk on: whether the walk of the command given last was cut, so that the command is not done yet."""
    if not obs["cut_walk"] or last is None or not legal(obs, last):
        return False
    if last[0] == "home":
        return bool(obs["in_bag"])
    if last[0] == "fetch" and not obs["auto_grab"] and obs["items"][last[1]]["kind"] == FLASK:
        return obs["robot"] not in obs["items"][last[1]]["stand"]  # auto_grab off: such a fetch is only a walk
    return last[0] in ("fetch", "grab") or (last[0] == "go" and obs["robot"] != last[1])


class PlanOnce:
    """See plan_once_then_fair_simple."""

    def __init__(self, width: int, think_ticks: int) -> None:
        self.width, self.think, self.todo, self.last = width, think_ticks, None, None
        self.thoughts, self.skipped = 0, 0

    def __call__(self, obs: dict):
        if self.todo is None:
            room, state = room_from(obs, guess(obs))
            if self.think:  # it knows how long it thinks: the line is planned from the tick the thought is done
                state = advance(room, state, ("wait", self.think))
            self.todo, self.thoughts = [c for _, c in best_plan(room, state, self.width)[1]], 1
            if self.think:
                return ("wait", self.think)
        if cut_short(obs, self.last):
            return self.last  # it never looks again, so it only finishes the command a wobble cut
        while self.todo:
            self.last = self.todo.pop(0)
            if usable(obs, self.last):
                return self.last
            self.skipped += 1
        self.last = None
        return fair_simple(obs)


def plan_once_then_fair_simple(width: int = 200, think_ticks: int = 0) -> PlanOnce:
    """Think once, at the first question: the best line found (best_plan) if every flask starts to wobble at the
    middle of its shown range. Then follow the line command by command with no second look; a command that can no
    longer be given, and a trip home with an empty bag, is skipped. A "fetch" of a flask stands under it until it
    wobbles, so the line bends to the true moments but its order never changes. With cut_walk on, a command whose
    walk was cut is given again. When the line is used up the fair simple rule plays on. New for every game.

    think_ticks 0 (today): the thought costs nothing. More: "one thought of N ticks at the start, then its list":
    the robot stands think_ticks at the first question (one wait), and the line is planned for the tick that wait
    ends. Nothing after that is charged: following a list is not a thought, and the fair simple rule at the end
    answers at once.

    With auto_grab off and take_early off a list cannot catch a flask (best_plan, `taking`): the line then holds
    plain items only, and any flask this player catches is caught by the fair simple rule after the line."""
    return PlanOnce(width, think_ticks)


class Stand:
    """charged(..., "stand"): the robot stands think_ticks before every command. A thought begins when the player is
    asked, on what is seen then. The robot stands think_ticks (one wait, never cut), then does the answer if it can
    still be given. If it cannot (the item went meanwhile), the next thought begins at once."""

    def __init__(self, player, think_ticks: int) -> None:
        self.player, self.think, self.answer, self.thoughts, self.dropped = player, think_ticks, None, 0, 0

    def __call__(self, obs: dict):
        answer, self.answer = self.answer, None
        if answer is not None and legal(obs, answer):
            return answer
        self.dropped += int(answer is not None)
        command, self.thoughts = self.player(obs), self.thoughts + 1
        if command is None or self.think <= 0:
            return command
        self.answer = command
        return ("wait", self.think)


class KeepGoing:
    """charged(..., "keep_going"): the robot keeps doing its old line while the new one is thought out. A thought
    begins at a question, on what is seen then, and takes think_ticks. Its answer is a line of commands:
    player.line(obs, the old line still to do) if the player has one, else the single command player(obs). When the
    thought is done its line replaces the old one at the next question (no command is cut) and the next thought begins
    there. Commands of a line that can no longer be given, and a trip home with an empty bag, are skipped. With nothing
    left of the old line the robot stands until the thought is done; but if the thought that begins on what is seen now
    already says "nothing more to do", the player has nothing more to do. At tick 0 there is no old line, so it stands
    through the first thought. With cut_walk on, a command of the line whose walk is cut is NOT given again: the line
    goes on without it."""

    def __init__(self, player, think_ticks: int) -> None:
        self.player, self.think, self.old, self.new, self.due, self.thoughts = player, think_ticks, [], [], None, 0
        self.skipped = 0

    def __call__(self, obs: dict):
        tick, nothing = obs["tick"], False
        if self.due is not None and tick >= self.due:  # the thought is done
            self.old, self.due = self.new, None
        if self.due is None:  # the next thought begins, on what is seen now
            answer = self.player.line(obs, list(self.old)) if hasattr(self.player, "line") else [self.player(obs)]
            self.new, self.due, self.thoughts = [c for c in answer if c is not None], tick + self.think, self.thoughts + 1
            nothing = not self.new
            if self.think <= 0:
                self.old, self.due = list(self.new), None
        while self.old:
            command = self.old.pop(0)
            if usable(obs, command):
                return command
            self.skipped += 1
        return None if nothing else ("wait", max(1, (self.due or tick) - tick))


class StandOncePerList:
    """charged(..., "stand", per="plan"): the maze's way of charging a standing thinker, in this task. The robot
    stands think_ticks once for a whole list of commands, not before every command. A thought begins when the player
    is asked and its list is used up, or when a wobble shows that the list did not know of (the maze's "news"). Its
    answer is made on what is seen then: player.line(obs, []) if the player has one, else the single command
    player(obs). The robot stands think_ticks (one wait, never cut) and then follows the list with no thought.
    Commands that can no longer be given, and a trip home with an empty bag, are skipped (as PlanOnce and KeepGoing
    do; the maze drops the whole plan there). If nothing of a new list can be given, the next thought begins at once.
    An empty answer: nothing more to do. With cut_walk on, a command whose walk was cut is not given again."""

    def __init__(self, player, think_ticks: int) -> None:
        self.player, self.think, self.todo, self.known, self.fresh = player, think_ticks, [], frozenset(), False
        self.thoughts, self.skipped = 0, 0

    def follow(self, obs: dict):
        while self.todo:
            command = self.todo.pop(0)
            if usable(obs, command):
                return command
            self.skipped += 1
        return None

    def __call__(self, obs: dict):
        showing = frozenset(i["id"] for i in obs["items"] if i["where"] == THERE and i["since"] is not None)
        fresh, self.fresh = self.fresh, False
        command = self.follow(obs) if fresh or showing <= self.known else None
        if command is not None:
            return command
        answer = self.player.line(obs, []) if hasattr(self.player, "line") else [self.player(obs)]
        self.todo, self.known, self.thoughts = [c for c in answer if c is not None], showing, self.thoughts + 1
        if not self.todo:
            return None
        if self.think > 0:
            self.fresh = True
            return ("wait", self.think)
        return self.follow(obs) or ("wait", 1)


PER = ("command", "plan")


def charged(player, think_ticks: int, mode: str = "stand", per: str = "command"):
    """The player, made to pay think_ticks of the run for every thought. mode "stand": see Stand, or with
    per="plan" StandOncePerList. mode "keep_going": see KeepGoing, which does not read `per`. All answer from what
    was seen when the thought began, not when it ended.
    Whether the player KNOWS it is charged is the player's own setting (search_player's `think`), not this one's."""
    if mode not in ("stand", "keep_going") or per not in PER:
        raise ValueError(f"mode {mode!r}, per {per!r}: use 'stand' or 'keep_going', and one of {PER}")
    if mode == "keep_going":
        return KeepGoing(player, think_ticks)
    return (Stand if per == "command" else StandOncePerList)(player, think_ticks)
