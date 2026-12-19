"""Players of the bench task (idea 6) that search. Each is called with the observation (bench_grid.observe) alone.

A search player gets the rules to simulate with, never the room: it rebuilds a room from what it sees plus its own
guess of the hidden wobble starts (bench_grid.room_from), and plays that forward with bench_grid.step.

  guess(obs, rng)       one possible future: a wobble start for every flask, drawn from what is left of its range
  roll(room, state)     play a guessed room on with the short rule; the value on the strip at the end
  best_plan(room, s)    the best line of fetches and trips home found in a room whose moments are all given
                        (it lives in bench_plan.py)
  carry(room, s, old, due)   where a robot that goes on with its old list will be when a thought is done
  search_player(...)    looks one command ahead over several guessed futures; its settings are listed there
  Steps                 the search-step counter every SearchPlayer keeps (player.steps); see its docstring

Neither search is proven to find the best play: one looks a single command ahead, the other keeps only the `width`
most promising lines after each command. Under pair_overlap (bench_rooms.make_room) the guessed futures still draw
every flask's start on its own: this search does not know that a neighbouring pair may tip together.

The players that think once, and the charge for thinking time (charged), are in bench_thinking.py.
"""

from __future__ import annotations

import random

from fastenough.design.bench_grid import FLASK, THERE, advance, legal, observe, room_from, saved
from fastenough.design.bench_plan import best_plan
from fastenough.design.bench_players import SHORT_WAIT, own_grab, short_rule

LONG = 20  # ticks: inside a search a standing rule looks again this often (or when a wobble starts)


class Steps:
    """A count of search steps (Dec 18, 2026). ONE STEP = ONE COMMAND PLAYED FORWARD IN A MODEL ROOM, that is one
    call of the grid version's rules (bench_grid.step or advance) made while planning: for the planner, each option
    tried in each guessed future and then each command the short rule plays on in that future (roll), and with
    think > 0 the standing and the carrying too; for the cheat planner, each command best_plan plays on a kept line,
    the probes in bench_plan.taking included. Why this unit and not states expanded: the planner expands no tree, it
    plays futures forward, while best_plan expands lines; the one thing both do is to call the rules for one command,
    and that call is where nearly all of the time goes. Observing, the short rule's own answer and legality checks
    are not counted. The counter reads nothing back into any decision.
      now      steps of the plan under way        total    steps of every plan of the run so far
      largest  the most steps one plan took       plans    how many plans were closed (close)"""

    def __init__(self) -> None:
        self.now, self.total, self.largest, self.plans = 0, 0, 0, 0

    def step(self, n: int = 1) -> None:
        self.now += n

    def close(self) -> None:
        """One plan is done: fold its steps into the run's."""
        self.total, self.largest, self.plans, self.now = self.total + self.now, max(self.largest, self.now), self.plans + 1, 0


def guess(obs: dict, rng: random.Random | None = None, shares=None) -> list:
    """A wobble start for every item, from the observation alone. A wobbling flask: the tick it began. A quiet flask:
    drawn evenly from what is left of its shown range (the next tick at the soonest), or its middle without rng.
    With `shares` (one number from 0 to 1 for each item): that share of the way through what is left of the range.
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
            if shares is not None:
                out.append(lo + int(shares[item["id"]] * (hi - lo + 1)))
            else:
                out.append(rng.randint(lo, hi) if rng else (lo + hi) // 2)
    return out


def usable(obs: dict, command) -> bool:
    """Whether a player that follows a list gives this command now: it is legal, and no trip home with an empty bag."""
    return legal(obs, command) and (command != ("home",) or bool(obs["in_bag"]))


def roll(room, state, rule=short_rule, think: int = 0, steps: Steps | None = None) -> int:
    """Play on from `state` with a rule, in a room whose moments are a guess: the value on the strip at the end.
    think 0 (today): the rule answers at once. A wait it gives is made to last until the next wobble starts, at most
    LONG ticks. So inside a search the rule looks again when something shows or every LONG ticks, not every tick.
    That keeps a search short; it is a simplification of the rule, and it can only make the search player worse.
    think > 0: every answer comes `think` ticks after its question and the robot stands meanwhile, as
    bench_thinking.Stand charges it; an answer that can no longer be given is dropped. No wait is made longer.
    `steps` (a Steps) counts every command played forward."""
    steps = steps or Steps()
    while state.tick < room.end:
        command = rule(observe(room, state))
        if command is None:
            break
        if think:
            state, _ = advance(room, state, ("wait", think)), steps.step()
            if not legal(observe(room, state), command):
                continue
        elif command[0] == "wait":
            ahead = [m - state.tick for m, w in zip(room.hidden, state.where) if m is not None and w == THERE and m > state.tick]
            command = ("wait", min([LONG] + ahead))
        state, _ = advance(room, state, command), steps.step()
    return saved(room, state)


def carry(room, state, old, due: int, steps: Steps | None = None):
    """The state at the first question at or after tick `due` of a robot that goes on with the list `old`, in a
    guessed room, as bench_thinking.KeepGoing plays it: a command it cannot use is skipped, and with nothing left
    of the list it stands until `due`. `steps` counts every command played forward."""
    old, steps = list(old), steps or Steps()
    while state.tick < min(due, room.end):
        obs, command = observe(room, state), None
        while old and command is None:
            command = old.pop(0)
            command = command if usable(obs, command) else None
        state, _ = advance(room, state, command or ("wait", due - state.tick)), steps.step()
    return state


def do(room, state, command, steps: Steps | None = None):
    """The state after a command given from a list: done if it can be used there, else skipped (no step counted)."""
    if not usable(observe(room, state), command):
        return state
    if steps is not None:
        steps.step()
    return advance(room, state, command)


class SearchPlayer:
    """See search_player."""

    def __init__(self, futures: int, foresight: bool, seed, rethink: int, width: int, fixed: bool, think: int) -> None:
        self.futures, self.foresight, self.seed, self.rethink, self.width = futures, foresight, seed, rethink, width
        self.fixed, self.think = fixed, think
        self.stood, self.plan, self.searches, self.shares = None, [], 0, None
        self.steps = Steps()  # search steps of the run (see Steps); one plan = one search, or one best_plan

    def __call__(self, obs: dict):
        if self.foresight:
            if not self.plan or self.plan[0][0] != obs["tick"]:  # no plan yet, or not where the plan expected to be
                self.plan = list(best_plan(*room_from(obs, obs["hidden"]), self.width, timed=True, steps=self.steps)[1])
                self.steps.close()
            return self.plan.pop(0)[1] if self.plan else None
        seen = (obs["robot"], tuple((i["where"], i["since"]) for i in obs["items"]))
        if self.stood and self.stood[0] == seen and obs["tick"] < self.stood[1] + self.rethink:
            return ("wait", SHORT_WAIT)  # standing, and nothing it can see has changed: no new search yet
        command = self.search(obs)
        self.stood = (seen, obs["tick"]) if self.stands(obs, command) else None
        return command

    @staticmethod
    def stands(obs: dict, command) -> bool:
        """The command only keeps the robot where it is: a wait, or with auto_grab off a fetch of the flask above it."""
        if command is None or command[0] == "wait":
            return command is not None
        item = obs["items"][command[1]] if command[0] == "fetch" and not obs["auto_grab"] else None
        return item is not None and item["kind"] == FLASK and obs["robot"] in item["stand"]

    def models(self, obs: dict) -> list:
        """The guessed futures, each a (room, state). fixed False: drawn new at every search. fixed True: every
        future keeps, for the whole run, one share for each flask (see guess), drawn at the first search."""
        if not self.fixed:
            rng = random.Random(f"bench search {self.seed} tick {obs['tick']}")
            return [room_from(obs, guess(obs, rng)) for _ in range(self.futures)]
        if self.shares is None:
            rng = random.Random(f"bench search {self.seed} fixed")
            self.shares = [[rng.random() for _ in obs["items"]] for _ in range(self.futures)]
        return [room_from(obs, guess(obs, shares=shares)) for shares in self.shares]

    def search(self, obs: dict, old=None):
        """The command with the best mean over the guessed futures of: do it, then let the short rule play on.
        think > 0 (it knows it is slow): in every future the robot first stands through the thought, or, when a list
        `old` is given (keep going), goes on with that list until the thought is done. Only then is the command
        done, if it still can be; and the short rule that plays on is charged `think` ticks an answer (roll).
        With `old` the short rule's "go" or short wait is not offered: a list must not open with one."""
        models, rule, aware = self.models(obs), short_rule(obs), bool(self.think) or old is not None
        if old is not None:
            models = [(room, carry(room, state, old, obs["tick"] + self.think, self.steps)) for room, state in models]
        elif self.think:
            models = [(room, advance(room, state, ("wait", self.think))) for room, state in models]
            self.steps.step(len(models))
        first = None if old is not None and rule is not None and rule[0] in ("go", "wait") else rule
        free, lists = len(obs["in_bag"]) < obs["bag"], old is not None  # a list is used later: the bag may differ then
        options = [own_grab(obs, ("fetch", i["id"])) for i in obs["items"] if (free or lists) and i["where"] == THERE]
        options = ([first] if first else []) + [c for c in options + ([("home",)] if obs["in_bag"] or lists else []) if c != first]
        best, top, self.searches = first, (None if rule else self.futures * obs["saved"]), self.searches + 1
        for command in options:  # the short rule's own command first: another must be strictly better to replace it
            total = 0
            for room, state in models:
                if aware:
                    state = do(room, state, command, self.steps)
                else:
                    state, _ = advance(room, state, command), self.steps.step()
                total += roll(room, state, think=self.think, steps=self.steps)
            if top is None or total > top + 1e-9:
                best, top = command, total
        self.steps.close()
        return best

    def line(self, obs: dict, old=()) -> list:
        """A whole line of commands, for a player that must go on without being asked (bench_thinking.KeepGoing):
        the searched command, then the best line found after it if every quiet flask wobbles at the middle of what
        is left of its range. think > 0: both are worked out from where the list `old` will have put the robot when
        the thought is done (carry), and the line does not open with a "go" or a short wait."""
        if self.foresight:
            line = [c for _, c in best_plan(*room_from(obs, obs["hidden"]), self.width, timed=True, steps=self.steps)[1]]
            self.steps.close()
            return line
        first = self.search(obs, list(old) if self.think else None)
        if first is None:
            return []
        room, state = room_from(obs, guess(obs))
        if self.think:
            state = do(room, carry(room, state, old, obs["tick"] + self.think, self.steps), first, self.steps)
        else:
            state, _ = advance(room, state, first), self.steps.step()
        line = [first] + [c for _, c in best_plan(room, state, self.width, steps=self.steps)[1]]
        self.steps.close()  # the line after the search counts as a second plan
        return line


def search_player(futures: int = 4, foresight: bool = False, seed=0, rethink: int = 1, width: int = 200,
                  fixed: bool = False, think: int = 0) -> SearchPlayer:
    """The search program. A new one must be made for every game (it remembers where it stood).

    foresight False (fair): it tries the short rule's command, every fetch it may give and "home", lets the short
    rule play on in each of its guessed futures (roll), and gives the command with the best mean. Its settings:
      futures  4      how many guessed futures (never the true moments)
      fixed    False  False: the futures are drawn new at every search (stream "bench search <seed> tick <tick>").
                      True: fixed for the run (stream "bench search <seed> fixed"; see SearchPlayer.models)
      rethink  1      1 = it searches at every question. More: while it stands and nothing it can see has changed,
                      it searches again only every `rethink` ticks (20 = every 2 s)
      think    0      0 = in its inner model it answers at once, whatever it is charged: it does not know it is slow.
                      More: it knows that each of its answers takes `think` ticks (see search and line)
    The defaults are the builder's and are kept so that old numbers reproduce. They are NOT a recommendation: the
    review found 4 new futures at every question the weakest setting it tried. WHICH SETTING IS "THE SEARCH" IS
    CR'S CHOICE AND IS NOT MADE. Until it is, bench_report prints the default ("search A") and "8 fixed futures,
    every 2 s" ("search B") in every report, with both gaps of each, to the fair simple rule and to the short rule.

    foresight True (UNFAIR, an upper reference only): it reads obs["hidden"], which bench_grid.play shows only when
    its caller passes unfair=True. It follows the best line found by best_plan in the true room, and plans again
    only if it is not where its plan expected."""
    return SearchPlayer(futures, foresight, seed, rethink, width, fixed, think)
