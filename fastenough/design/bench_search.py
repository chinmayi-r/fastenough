"""Players of the bench task (idea 6) that search. Each is called with the observation (bench_grid.observe) alone.

A search player gets the rules to simulate with, never the room: it rebuilds a room from what it sees plus its own
guess of the hidden wobble starts (bench_grid.room_from), and plays that forward with bench_grid.step.

  guess(obs, rng)       one possible future: a wobble start for every flask, drawn from what is left of its range
  roll(room, state)     play a guessed room on with the short rule; the value on the strip at the end
  best_plan(room, s)    the best line of fetches and trips home found in a room whose moments are all given
  search_player(...)    looks one command ahead over several guessed futures, again at every question
  plan_once_then_fair_simple()   thinks at the first question only, then follows its line, then the fair simple rule

Neither search is proven to find the best play: one looks a single command ahead, the other keeps only the `width`
most promising lines after each command.

  charged(player, think_ticks, mode)   the same player, made to pay for its thinking in ticks of the run
"""

from __future__ import annotations

import dataclasses
import random

from fastenough.design.bench_grid import BAG, FLASK, RUINED, THERE, advance, legal, observe, room_from, saved, step
from fastenough.design.bench_players import SHORT_WAIT, fair_simple, short_rule

LONG = 20  # ticks: inside a search a standing rule looks again this often (or when a wobble starts)


def guess(obs: dict, rng: random.Random | None = None) -> list:
    """A wobble start for every item, from the observation alone. A wobbling flask: the tick it began. A quiet flask:
    drawn evenly from what is left of its shown range (the next tick at the soonest), or its middle without rng.
    A flask no longer on the bench: 0, never used. A plain item: None."""
    out = []
    for item in obs["items"]:
        if item["kind"] != FLASK:
            out.append(None)
        elif item["where"] != THERE:
            out.append(0)
        elif item["since"] is not None:
            out.append(item["since"])
        else:
            lo = max(item["range"][0], obs["tick"] + 1)
            hi = max(item["range"][1], lo)
            out.append(rng.randint(lo, hi) if rng else (lo + hi) // 2)
    return out


def roll(room, state, rule=short_rule) -> int:
    """Play on from `state` with a rule, in a room whose moments are a guess: the value on the strip at the end.
    A wait the rule gives is made to last until the next wobble starts, at most LONG ticks. So inside a search the
    rule looks again when something shows or every LONG ticks, not every tick. That keeps a search short; it is a
    simplification of the rule, and it can only make the search player worse, not the rule."""
    while state.tick < room.end:
        command = rule(observe(room, state))
        if command is None:
            break
        if command[0] == "wait":
            ahead = [m - state.tick for m, w in zip(room.hidden, state.where) if m is not None and w == THERE and m > state.tick]
            command = ("wait", min([LONG] + ahead))
        state = advance(room, state, command)
    return saved(room, state)


def best_plan(room, state, width: int = 200) -> tuple:
    """(value on the strip, [(the tick it starts, command)]) of the best line found in a room whose moments are all
    given: the true ones for foresight, guessed ones otherwise. Lines are made of ("fetch", k) and ("home",) only; a
    fetch that would not get its item is not tried. After each command only the `width` most promising lines are
    kept (value saved, plus 0.9 of the value in the bag, less half the room's value per run for the time used).
    It plans as if no walk were ever cut (cut_walk): a cut walk only means being asked again on the way."""
    room = dataclasses.replace(room, cut_walk=False)
    rate, value = 0.5 * room.total / room.end, [it.value for it in room.items]
    start = saved(room, state)
    best, front = (start, state.tick, []), [(state, [])]
    while front:
        found = {}
        for s, line in front:
            carried = sum(w in (BAG, RUINED) for w in s.where)
            options = [("fetch", k) for k, w in enumerate(s.where) if w == THERE] if carried < room.bag else []
            for command in options + ([("home",)] if carried else []):
                after = step(room, s, command)
                if after.where == s.where:  # the item was not got, or the run ended on the way
                    continue
                key = (after.cell, after.where)
                if key not in found or after.tick < found[key][0].tick:
                    found[key] = (after, line + [(s.tick, command)])
        for after, line in found.values():
            now = saved(room, after)
            if now > best[0] or (now == best[0] and now > start and after.tick < best[1]):  # as much, sooner
                best = (now, after.tick, line)
        promise = lambda f: saved(room, f[0]) + 0.9 * sum(v for v, w in zip(value, f[0].where) if w == BAG) - rate * f[0].tick
        front = sorted(found.values(), key=promise, reverse=True)[:width]
    return best[0], best[2]


class SearchPlayer:
    """See search_player."""

    def __init__(self, futures: int, foresight: bool, seed, rethink: int, width: int) -> None:
        self.futures, self.foresight, self.seed, self.rethink, self.width = futures, foresight, seed, rethink, width
        self.stood, self.plan, self.searches = None, [], 0

    def __call__(self, obs: dict):
        if self.foresight:
            if not self.plan or self.plan[0][0] != obs["tick"]:  # no plan yet, or not where the plan expected to be
                self.plan = list(best_plan(*room_from(obs, obs["hidden"]), self.width)[1])
            return self.plan.pop(0)[1] if self.plan else None
        seen = (obs["robot"], tuple((i["where"], i["since"]) for i in obs["items"]))
        if self.stood and self.stood[0] == seen and obs["tick"] < self.stood[1] + self.rethink:
            return ("wait", SHORT_WAIT)  # standing, and nothing it can see has changed: no new search yet
        command = self.search(obs)
        self.stood = (seen, obs["tick"]) if command is not None and command[0] == "wait" else None
        return command

    def search(self, obs: dict):
        """The command with the best mean over the guessed futures of: do it, then let the short rule play on."""
        rng = random.Random(f"bench search {self.seed} tick {obs['tick']}")
        models = [room_from(obs, guess(obs, rng)) for _ in range(self.futures)]
        first, free = short_rule(obs), len(obs["in_bag"]) < obs["bag"]
        options = [("fetch", i["id"]) for i in obs["items"] if free and i["where"] == THERE]
        options = ([first] if first else []) + [c for c in options + ([("home",)] if obs["in_bag"] else []) if c != first]
        best, top, self.searches = first, (None if first else self.futures * obs["saved"]), self.searches + 1
        for command in options:  # the short rule's own command first: another must be strictly better to replace it
            total = sum(roll(room, advance(room, state, command)) for room, state in models)
            if top is None or total > top + 1e-9:
                best, top = command, total
        return best

    def line(self, obs: dict) -> list:
        """A whole line of commands, for a player that must go on without being asked (bench_thinking.KeepGoing):
        the searched command, then the best line found after it if every quiet flask wobbles at the middle of what
        is left of its range."""
        if self.foresight:
            return [c for _, c in best_plan(*room_from(obs, obs["hidden"]), self.width)[1]]
        first = self.search(obs)
        if first is None:
            return []
        room, state = room_from(obs, guess(obs))
        return [first] + [c for _, c in best_plan(room, advance(room, state, first), self.width)[1]]


def search_player(futures: int = 4, foresight: bool = False, seed=0, rethink: int = 1, width: int = 200) -> SearchPlayer:
    """The search program. A new one must be made for every game (it remembers where it stood).

    foresight False (fair): at every question it draws `futures` possible futures from the shown ranges (stream
    "bench search <seed> tick <tick>"; never the true moments), tries the short rule's command, every fetch it may
    give and "home", lets the short rule play on in each future (roll), and gives the command with the best mean.
    rethink: 1 = it searches again at every question. More: while it stands in short waits and nothing it can see
    has changed, it searches again only every `rethink` ticks (an economy for long sweeps; not the default).

    foresight True (UNFAIR, an upper reference only): bench_grid.play shows it the true moments. It follows the
    best line found by best_plan in the true room, and plans again only if it is not where its plan expected."""
    return SearchPlayer(futures, foresight, seed, rethink, width)


def cut_short(obs: dict, last) -> bool:
    """With cut_walk on: whether the walk of the command given last was cut, so that the command is not done yet."""
    if not obs["cut_walk"] or last is None or not legal(obs, last):
        return False
    if last[0] == "home":
        return bool(obs["in_bag"])
    return last[0] == "fetch" or (last[0] == "go" and obs["robot"] != last[1])


class PlanOnce:
    """See plan_once_then_fair_simple."""

    def __init__(self, width: int) -> None:
        self.width, self.todo, self.last = width, None, None

    def __call__(self, obs: dict):
        if self.todo is None:
            self.todo = [c for _, c in best_plan(*room_from(obs, guess(obs)), self.width)[1]]
        if cut_short(obs, self.last):
            return self.last  # it never looks again, so it only finishes the command a wobble cut
        while self.todo:
            self.last = self.todo.pop(0)
            if legal(obs, self.last) and (self.last != ("home",) or obs["in_bag"]):
                return self.last
        self.last = None
        return fair_simple(obs)


def plan_once_then_fair_simple(width: int = 200) -> PlanOnce:
    """Think once, at the first question: the best line found (best_plan) if every flask starts to wobble at the
    middle of its shown range. Then follow the line command by command with no second look; a command that can no
    longer be given, and a trip home with an empty bag, is skipped. A "fetch" of a flask stands under it until it
    wobbles, so the line bends to the true moments but its order never changes. With cut_walk on, a command whose
    walk was cut is given again. When the line is used up the fair simple rule plays on. New for every game."""
    return PlanOnce(width)


class Stand:
    """charged(..., "stand"): the robot stands think_ticks before every command. A thought begins when the player is
    asked, on what is seen then. The robot stands think_ticks (one wait, never cut), then does the answer if it can
    still be given. If it cannot (the item went meanwhile), the next thought begins at once."""

    def __init__(self, player, think_ticks: int) -> None:
        self.player, self.think, self.answer, self.thoughts = player, think_ticks, None, 0
        self.foresight = bool(getattr(player, "foresight", False))

    def __call__(self, obs: dict):
        answer, self.answer = self.answer, None
        if answer is not None and legal(obs, answer):
            return answer
        command, self.thoughts = self.player(obs), self.thoughts + 1
        if command is None or self.think <= 0:
            return command
        self.answer = command
        return ("wait", self.think)


class KeepGoing:
    """charged(..., "keep_going"): the robot keeps doing its old line while the new one is thought out. A thought
    begins at a question, on what is seen then, and takes think_ticks. Its answer is a line of commands: player.line(obs)
    if the player has one, else the single command player(obs). When the thought is done its line replaces the old one
    at the next question (no command is cut) and the next thought begins there. Commands of a line that can no longer
    be given, and a trip home with an empty bag, are skipped. With nothing left of the old line the robot stands
    until the thought is done; but if the thought that begins on what is seen now already says "nothing more to do",
    the player has nothing more to do. At tick 0 there is no old line, so it stands through the first thought.
    With cut_walk on, a command of the line whose walk is cut is NOT given again: the line goes on without it."""

    def __init__(self, player, think_ticks: int) -> None:
        self.player, self.think, self.old, self.new, self.due, self.thoughts = player, think_ticks, [], [], None, 0
        self.foresight = bool(getattr(player, "foresight", False))

    def __call__(self, obs: dict):
        tick, nothing = obs["tick"], False
        if self.due is not None and tick >= self.due:  # the thought is done
            self.old, self.due = self.new, None
        if self.due is None:  # the next thought begins, on what is seen now
            answer = self.player.line(obs) if hasattr(self.player, "line") else [self.player(obs)]
            self.new, self.due, self.thoughts = [c for c in answer if c is not None], tick + self.think, self.thoughts + 1
            nothing = not self.new
            if self.think <= 0:
                self.old, self.due = list(self.new), None
        while self.old:
            command = self.old.pop(0)
            if legal(obs, command) and (command != ("home",) or obs["in_bag"]):
                return command
        return None if nothing else ("wait", max(1, (self.due or tick) - tick))


def charged(player, think_ticks: int, mode: str = "stand"):
    """The player, made to pay think_ticks of the run for every thought. mode "stand": see Stand. mode
    "keep_going": see KeepGoing. Both answer from what was seen when the thought began, not when it ended."""
    if mode not in ("stand", "keep_going"):
        raise ValueError(f"mode {mode!r}: use 'stand' or 'keep_going'")
    return (Stand if mode == "stand" else KeepGoing)(player, think_ticks)
