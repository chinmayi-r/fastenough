"""Two slow players of the bench task (idea 6) that the second review of Dec 8, 2026 found missing (its part 3 b,
"must fix" 2 and 3). Both are new rows of bench_report. No existing player, list or default is changed by them.

  list_once(think_ticks, blind)   One thought at the first question, then its list, then NOTHING: no rule plays on
                                  after the list, so every flask it catches is caught by the list itself.
                                  blind=True, with auto_grab off and take_early off: for a flask the list holds
                                  "walk under it, grab", and the grab is given on the last tick of the flask's
                                  shown range, by the clock, whether or not the flask is seen to wobble. Such a
                                  grab can never ruin the flask. It catches it only if the wobble began in the
                                  last wobble - grab + 1 ticks of the range (6 today): about 6 / (the range's
                                  width + 1), 1 flask in 18 by the review's count. With auto_grab on or take_early
                                  on a list can take a flask anyway, and the list is the ordinary one.
  free_grab(player)               The same player in a body whose hand closes by itself: "a slow planner chooses
                                  where to stand; the grab itself is a free reflex". With auto_grab off the player
                                  is shown the room as if auto_grab were on, so its ("fetch", flask) means "go and
                                  stand under it". The body then does what the fair simple rule does under a flask
                                  (bench_players.own_grab): it gives the fetch again every tick, which costs no
                                  thought, and gives ("grab", k) at once when the wobble shows. The planner is
                                  asked again only when the flask is in the bag or gone. So the planner pays its
                                  thinking ticks for choosing and nothing for the grab. With auto_grab on the rules
                                  already give every body this reflex, and the player is passed through unchanged.

What list_once reads after its thought: the clock (a blind grab waits for its tick) and whether its next command can
still be given (as every list here: a command that cannot, and a trip home with an empty bag, is skipped). It never
looks at whether a flask wobbles. Counted for bench_report: thoughts, skipped, blind_grabs (grabs given blind),
reflex_grabs (grabs given by the reflex; a grab given too late to catch is counted too).

Not tuned: nothing here was set after a score was seen. The chance by which a blind grab is weighed is arithmetic
(bench_plan.blind_room).
"""

from __future__ import annotations

from fastenough.design.bench_grid import FLASK, THERE, advance, legal, room_from
from fastenough.design.bench_plan import best_plan, blind_room
from fastenough.design.bench_search import guess, usable
from fastenough.design.bench_thinking import cut_short


class ListOnce:
    """See list_once."""

    def __init__(self, width: int, think_ticks: int, blind: bool) -> None:
        self.width, self.think, self.blind, self.todo, self.last = width, think_ticks, blind, None, None
        self.thoughts, self.skipped, self.blind_grabs = 0, 0, 0

    def __call__(self, obs: dict):
        timed = self.blind and not obs["auto_grab"] and not obs["take_early"]  # only then is a grab "blind"
        if self.todo is None:
            room, state = room_from(obs, guess(obs))
            if timed:
                room = blind_room(room, state)
            if self.think:  # it knows how long it thinks: the list is planned from the tick the thought is done
                state = advance(room, state, ("wait", self.think))
            line = [c for _, c in best_plan(room, state, self.width, timed=timed)[1]]
            self.todo, self.thoughts = [c for c in line if not (timed and c[0] == "wait")], 1  # it waits by the clock
            if self.think:
                return ("wait", self.think)
        if cut_short(obs, self.last):
            return self.last  # cut_walk: it only finishes the command a wobble cut
        while self.todo:
            command = self.todo[0]
            if not usable(obs, command):
                self.todo.pop(0)
                self.skipped += 1
                continue
            if timed and command[0] == "grab":
                last_tick = obs["items"][command[1]]["range"][1]
                if obs["tick"] < last_tick:
                    return ("wait", last_tick - obs["tick"])  # the grab stays first in the list
                self.blind_grabs += 1
            self.last = self.todo.pop(0)
            return self.last
        self.last = None
        return None  # nothing after the list


def list_once(width: int = 200, think_ticks: int = 0, blind: bool = False) -> ListOnce:
    """One thought at the first question (the robot stands think_ticks, one wait), then the best list found
    (bench_plan.best_plan) from the tick the thought ends, followed with no second look, then nothing. New for every
    game. blind=False: the list of bench_thinking.plan_once_then_fair_simple, with no rule after it. blind=True: see
    the top of this file; the list is planned in bench_plan.blind_room, where a flask is worth its value times the
    chance that a grab on the last tick of its range catches it."""
    return ListOnce(width, think_ticks, blind)


class FreeGrab:
    """See free_grab."""

    def __init__(self, planner) -> None:
        self.planner, self.under, self.reflex_grabs = planner, None, 0

    def __call__(self, obs: dict):
        if obs["auto_grab"]:
            return self.planner(obs)
        if self.under is None:
            command = self.planner({**obs, "auto_grab": True})
            if not (legal(obs, command) and command[0] == "fetch" and obs["items"][command[1]]["kind"] == FLASK):
                return command
            self.under = command[1]  # the planner has chosen where to stand; from here the body acts by itself
        item = obs["items"][self.under]
        if item["where"] != THERE or len(obs["in_bag"]) >= obs["bag"]:
            self.under = None  # in the bag, or gone: the planner is asked again
            return self(obs)
        if item["since"] is None and not obs["take_early"]:
            return ("fetch", self.under)  # walk under it; under it this stands one tick and costs no thought
        self.reflex_grabs += 1
        return ("grab", self.under)


def free_grab(planner) -> FreeGrab:
    """`planner` (a player, new for every game, for example bench_thinking.charged(...)) in a body with a grab
    reflex: see the top of this file. Whatever the planner is charged for thinking, it is charged as before."""
    return FreeGrab(planner)
