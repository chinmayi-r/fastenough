"""The players of a trial of "people walking through the room", each with the sentence its line begins with.
Read by people_report.py, which plays them and prints the lines.

Which rows are which, so that nobody reads a row for another:
    - The task doc, idea 5, names two players. "LLM alone: its plan is for where the people were when it started
      thinking": the row that begins "The doc's 'LLM alone'" (people_thinking, mode "stale"). "Reflex alone: it
      steps aside": no player; it is the room setting step_aside (people_aside.py, --step-aside), under which
      the built simple rule is the nearest thing: its body steps aside and it plans no way round anybody.
    - The three rows that begin "A careful thinker" know how long their thought takes and plan for the moment
      it ends. They are NOT the doc's "LLM alone".
    - "Stands still" is a floor: it scores 0, as random play does after the cut at 0.
    - The search is played under three seeds (the report's and two more), because in the review the seed alone
      moved the sum of three rooms by 3 points of 39 with the roster shown and by 9 with it hidden (four seeds).
"""

from __future__ import annotations

from typing import NamedTuple

from fastenough.design.people_view import unfair_people
from fastenough.design.people_players import (built_simple, fair_simple, random_play, script_short, script_simple,
                                              short_rule, stand_still)
from fastenough.design.people_search import FUTURES, Search, plan_once_then_fair_simple, search_player
from fastenough.design.people_thinking import charged

FORESIGHT = "UNFAIR reference: the search program with foresight (told every pick length, and the roster if hidden)"
STALE = "The doc's 'LLM alone': plans for where the people were"
SEEDS = 3  # the search is played under this many seeds


class Entry(NamedTuple):
    """One row of a trial. make: (room, room number, beam width) -> a fresh player for one run."""
    wording: str
    make: object
    seed: object = None   # room number -> the name of its stream of guesses; None: it draws no guesses
    futures: object = ""  # how many futures it counts with; "": it does not search
    group: str = ""       # "seeds": one of the rows of the same search under SEEDS seeds


def seed_of(search_seed, number, which=0):
    """The name of a search's stream of guesses in room `number`. search_seed None: the room number, as the
    report always named it. Else "<search_seed> room <number>". which 1, 2: the further seeds of the row group,
    the same name with " seed 2", " seed 3" added."""
    base = number if search_seed is None else f"{search_seed} room {number}"
    return base if which == 0 else f"{base} seed {which + 1}"


def players(think=3, per="command", sees="start", futures=FUTURES, search_seed=None, check="worth"):
    """The rows of a trial, as a list of Entry. think: seconds a thought takes. per, sees, check: see
    people_thinking.py. futures: guessed futures of every search. search_seed: see seed_of."""
    ticks = 10 * think
    seed = lambda which=0: lambda number: seed_of(search_seed, number, which)
    first = seed()
    rule = lambda wording, player: Entry(wording, lambda room, number, width: player)

    def search(wording, which):
        mine = seed(which)
        return Entry(wording, lambda room, number, width: search_player(mine(number), width, futures), mine, futures,
                     "seeds")

    def once(wording, think_ticks):
        return Entry(wording, lambda room, number, width: plan_once_then_fair_simple(
            first(number), width, futures, think_ticks=think_ticks, check=check), first, futures)

    def thinker(wording, mode):
        return Entry(wording, lambda room, number, width: charged(
            Search(first(number), width, futures), ticks, mode, per, sees, check), first, futures)

    careful = f"A careful thinker (it knows a thought takes {think} s and plans for the moment the thought ends)"
    return [
        Entry("Random play", lambda room, number, width: random_play(number)),
        rule("Stands still on the strip for the whole run (the floor: nothing brought home, nobody met)", stand_still),
        rule("The built simple rule (most valuable item, then home; it does not look at people)", built_simple),
        rule("THE simple rule: the paper's fair simple rule (fixed; each of its three counts by its own clock)",
             fair_simple),
        rule("The paper's best short rule (most value per second; waits at the door nearest the best item left)",
             short_rule),
        rule("For comparison, the fair simple rule with the paper script's count", script_simple),
        rule("For comparison, the short rule with the paper script's count", script_short),
        search("The search program, free thinking, no foresight", 0),
        search("The same search under a second seed", 1),
        search("The same search under a third seed", 2),
        Entry(FORESIGHT, lambda room, number, width: search_player(first(number), width, foresight=True,
                                                                  truth=unfair_people(room)), None, 1),
        once("Plan once at tick 0 with a free thought, then the fair simple rule", 0),
        once(f"One thought of {think} s at tick 0, planned for the moment it ends, then its plan, then the fair "
             "simple rule", ticks),
        thinker(f"{careful} that stands wherever it is, charged for every {per}. Not the doc's 'LLM alone'", "stand"),
        thinker(f"{careful} that thinks only on the strip. Not the doc's 'LLM alone'", "strip_only"),
        thinker(f"{careful} that keeps following its old plan while it thinks. Not the doc's 'LLM alone'",
                "keep_walking"),
        thinker(f"{STALE} ({think} s a thought, charged for every {per}; it plans as if the answer came at once "
                "and carries it out, unchecked, when the thought ends)", "stale"),
    ]
