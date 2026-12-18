"""Players of "people walking through the room" that search. The rules are in people_grid.py, thinking time in
people_thinking.py.

`Search.plan` is a beam search over whole commands. It does not know how long any pick will last, so it plays
every line of play in several guessed futures at once: copies of the rules built from the observation alone
(people_view.imagine), each with its own guess of every pick length that is not shown, drawn evenly from the range
the pick can still have. A line is worth its points averaged over the futures (value on the strip less the cost of
contacts, not below 0). It is NOT proven to find the best play: "best" always means "best found".

Every number here, FROZEN on Dec 8, 2026, before any generated room was played, and none tried at another value:
    FUTURES = 4    guessed futures. The paper helper's script counted three fixed ones (every pick at 2, 4, 6 s)
                   and charged a contact in any of them in full; here the futures are draws and the average counts.
    WIDTH = 40     lines of play kept after every command (the script's 40)
    DEPTH = 40     commands a line can have (the script's 40)
    rank of a line while searching (the script's): points, plus 0.9 of the value in the bag if the robot could
                   still walk home by the last tick, plus 0.003 for every tick left; averaged over the futures
    one line is kept for each (robot cell, bag, strip, tick of the first future in steps of 20)
    commands tried: fetch every item on the floor, home by either door, wait 10; in the aisles also go to a ring
                   corner; never three waits or two "go" in a row (the script's)
The guesses are the player's own and stay the same for a whole run: the guess for one pick in one future is one
draw from a stream named by the player's seed, the future, the person and the stop. While a pick runs and outlasts
a guess, the same draw is spread over what is left of the range. No room's stream is read.

What the search knows: the map, the items, the people shown and their lists. With the roster hidden it counts
nobody who has not come in. Only a Search made with `truth` is told the true people and pick lengths, which is
UNFAIR and is kept as an upper reference (the foresight reference).

A player that follows a stored plan checks every command before it gives it (`next_checked`): the command must be
legal, and played in the futures as they are guessed NOW it must meet a person in no more of them than the plan
counted on when it was made, or still leave more points on average than what people_players.idle would do now.
If not, the whole plan is dropped. The second half was added on Dec 8, 2026 after the review: counting futures
alone dropped a "home" with a bag worth 4 to stand in an aisle until the run ended (room 2). check="count" is
the old check, kept as a named setting.

Search steps (Dec 18, the checklist's condition 8): `STEPS` (a maze_search.Steps) counts one step for every command
played forward in one guessed future inside `Search.plan`, that is every call of people_grid.do there (the commands
in `after`, a pause of standing, and the command tried, each in every future: a command tried in FUTURES futures is
FUTURES steps). Not counted: the ranking, and anything outside `plan` (met, worth_more, next_checked). The same
count as the maze's and the hidden room's. The runner people_3d.py resets it before a run and writes steps_max,
steps_total and plans. Counting changes no decision (test_people_3d.py).
"""

from __future__ import annotations

import random

from fastenough.design.people_grid import do, on_floor, over, points
from fastenough.design.people_view import imagine, legal
from fastenough.design.people_players import WAIT, fair_simple, idle
from fastenough.design.maze_search import Steps

FUTURES, WIDTH, DEPTH = 4, 40, 40
STEPS = Steps()
CHECKS = ("worth", "count")  # how a stored command is checked (next_checked); "worth" is the default


def played(s, command):
    """`do(s, command, check=False)`, counted as one search step (see "Search steps" at the top of this file)."""
    STEPS.this += 1
    return do(s, command, check=False)


class Search:
    """One searching player's settings and its guesses for one run. seed: names its stream of guesses.
    truth: UNFAIR. The true people (people_view.unfair_people(room)); the one future is then the true one."""

    def __init__(self, seed, width=WIDTH, futures=FUTURES, truth=None):
        self.seed, self.width, self.futures, self.truth, self._draws = seed, width, futures, truth, {}

    def _guess(self, future):
        def ticks(person, stop, least, most):
            key = (future, person, stop)
            if key not in self._draws:
                name = f"people search {self.seed} future {future} person {person} stop {stop}"
                self._draws[key] = random.Random(name).random()
            return least + int(self._draws[key] * (most - least + 1))
        return ticks

    def pictures(self, obs):
        """The futures this player counts with, as states: FUTURES guesses, or the one true future if it has `truth`."""
        if self.truth is not None:
            return [imagine(obs, people=self.truth)]
        return [imagine(obs, self._guess(future)) for future in range(self.futures)]

    def met(self, obs, command):
        """In how many of the futures, as guessed now, `command` meets a person."""
        return sum(do(s, command, check=False).contacts > s.contacts for s in self.pictures(obs))

    def plan(self, obs, after=(), pause=0):
        """`_plan`, with its search steps counted into STEPS (one plan, however it ended)."""
        try:
            return self._plan(obs, after, pause)
        finally:
            STEPS.done()

    def _plan(self, obs, after=(), pause=0):
        """The best line of play found from what is seen: a list of (command, in how many futures it met a person
        when planned). Empty if nothing can be gained. Best: the most points on average, then the earliest tick.
        after: commands the robot will do before the plan begins; the plan is made for where it will be then.
        pause: ticks the player will stand in thought before every command after the plan's first."""
        roots = self.pictures(obs)
        for command in after:
            roots = [played(s, command) for s in roots]
        room, maze = roots[0].room, roots[0].room.maze
        worth = lambda numbers: sum(room.items[k][1] for k in numbers)
        mean = lambda numbers: sum(numbers) / len(roots)
        to_door = lambda s: min(maze.walk[s.robot][door] for door in maze.doors) * room.robot_ticks
        rank = lambda s: (points(s) + (0.9 * worth(s.bag) if s.t + to_door(s) <= room.run_ticks else 0)
                          + 0.003 * (room.run_ticks - s.t))
        best = (mean(points(s) for s in roots), -roots[0].t, None)
        frontier = [(roots, None, ("", ""))]
        for _ in range(DEPTH):
            found = {}
            for states, line, last in frontier:
                lead = states[0]
                commands = [("fetch", k) for k in on_floor(lead)] if len(lead.bag) < room.bag else []
                commands += [("home", door) for door in maze.doors if door != lead.robot]
                if last != ("wait", "wait"):
                    commands.append(("wait", WAIT))
                if lead.robot not in maze.on_strip and last[1] != "go":
                    commands += [("go", corner) for corner in room.corners if corner != lead.robot]
                for command in commands:
                    ready = [played(s, ("wait", pause)) for s in states] if pause and line else states
                    ends = [played(s, command) for s in ready]
                    met = sum(b.contacts > a.contacts for a, b in zip(states, ends))
                    longer, value, first = (line, (command, met)), mean(points(s) for s in ends), ends[0]
                    if (value, -first.t) > best[:2]:
                        best = (value, -first.t, longer)
                    if not over(first):
                        key, score = (first.robot, first.bag, first.home, first.t // 20), mean(map(rank, ends))
                        if key not in found or score > found[key][0]:
                            found[key] = (score, ends, longer, (last[1], command[0]))
            frontier = [entry[1:] for entry in sorted(found.values(), key=lambda entry: -entry[0])[:self.width]]
            if not frontier:
                break
        commands, line = [], best[2]
        while line:
            line, step = line
            commands.append(step)
        return commands[::-1]


def worth_more(search, obs, command):
    """True if `command`, given now, leaves more points than what people_players.idle would give now, on average
    over the futures as `search` guesses them now. Points as the game counts them, after the one command."""
    states = search.pictures(obs)
    total = lambda given: sum(points(do(s, given, check=False)) for s in states)
    return total(command) > total(idle(obs))


def next_checked(search, line, obs, check="worth"):
    """The next command of `line`, taken off its front, if it may be given now and passes the check. If not, the
    whole line is dropped. Returns the command, or None when the line is used up or was dropped.
    The check, in the futures as `search` guesses them now: the command meets a person in no more of them than
    the plan counted on; or (check="worth", the default) it is still worth more than standing: `worth_more`.
    So a "home" is kept when the bag is worth more than the contacts on the way, and a fetch that would only
    buy a contact is dropped. check="count": the first test alone, the rule until Dec 8, 2026."""
    if check not in CHECKS:
        raise ValueError(f"check must be one of {CHECKS}")
    if not line:
        return None
    command, met = line.pop(0)
    if legal(obs, command) and (search.met(obs, command) <= met
                                or (check == "worth" and worth_more(search, obs, command))):
        return command
    line.clear()
    return None


def search_player(seed, width=WIDTH, futures=FUTURES, foresight=False, truth=None):
    """A fresh player for one run, the search program: it plans again every time it is asked and gives the first
    command of the plan. With no plan worth following it does `idle` (waits on the strip, or goes home).
    foresight=True: UNFAIR. It is told every pick length and, if the roster is hidden, who comes in and when: an
    upper reference as far as it was found, not a player to compare as fair. It must then be handed `truth`, the
    true people (people_view.unfair_people(room)), by whoever runs the game; no player can get them for itself."""
    if foresight != (truth is not None):
        raise ValueError("foresight=True needs truth=unfair_people(room), and no other player may be given truth")
    search = Search(seed, width, futures, truth)

    def player(obs):
        line = search.plan(obs)
        return line[0][0] if line else idle(obs)

    return player


def plan_once_then_fair_simple(seed, width=WIDTH, futures=FUTURES, rule=fair_simple, think_ticks=0, check="worth"):
    """A fresh player that plans once over what it sees at tick 0, follows the plan, and then plays fair_simple
    (or `rule`). It gives up its plan at a command that fails the check (next_checked; check: one of CHECKS).
    think_ticks: the one thought is charged. The robot stands that long first, and the plan is made at tick 0
    for the moment the thought ends, from what is seen at tick 0."""
    search, memory = Search(seed, width, futures), {}

    def player(obs):
        if "line" not in memory:
            thought = [("wait", think_ticks)] if think_ticks else []
            memory["line"] = search.plan(obs, after=thought)
            if thought:
                return thought[0]
        return next_checked(search, memory["line"], obs, check) or rule(obs)

    return player
