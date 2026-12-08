"""A small trial of the follower in the maze: every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.maze_report --rooms 3 --follower-ticks 6 --tie random --contact ends

The laptop is for tests and trials of at most 3 rooms. More rooms is a sweep: this file refuses it unless
--allow-sweep is passed, and a sweep needs CR's yes first (what, where, how long).
No simulator and no AI model is used. One run of a room takes well under a second for a rule and a few seconds
for a player that searches.
"""

from __future__ import annotations

import argparse
import time
from functools import partial

from fastenough.design.maze_grid import play, score, unfair_calls
from fastenough.design.maze_players import (built_simple, fair_simple, fair_simple_direct_home, nearest_safe,
                                            random_play)
from fastenough.design.maze_replayed import author_simple, four_line_rule, lure_rule
from fastenough.design.maze_rooms import NAMES, make_room
from fastenough.design.maze_search import WIDTH, plan, plan_once_then_fair_simple, plan_once_then_stand, search_player
from fastenough.design.maze_thinking import charged

MOST_ROOMS = 3
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs CR's yes before it is started: "
            "say what will run, where, and for how long.")


def foresight(room, width):
    """UNFAIR: the search program told the calls to come. An upper reference, not a player to compare as fair."""
    return lambda obs: search_player(obs, width, foresight=True, calls=unfair_calls(room, obs["tick"]))


def thinker(seconds, mode):
    return lambda room, number, width: charged(partial(plan, width=width), 10 * seconds, mode)


# (the line's wording, a function (room, room number, beam width) -> a fresh player for one run)
PLAYERS = [
    ("Random play", lambda room, number, width: random_play(number)),
    ("The built simple rule (most valuable item, then home; it does not look at the follower)",
     lambda room, number, width: built_simple),
    ("The fair simple rule (fixed; two doors, the follower counted in its clock check)",
     lambda room, number, width: fair_simple),
    ("The fair simple rule with the stricter clock check (a door must be reachable by one direct walk)",
     lambda room, number, width: fair_simple_direct_home),
    ("Nearest safe item first", lambda room, number, width: nearest_safe),
    ("The design author's simple rule, as the author's script played it", lambda room, number, width: author_simple),
    ("The design author's lure rule, as the author's script played it", lambda room, number, width: lure_rule()),
    ("The attacker's four-line rule, as the attacker's script played it",
     lambda room, number, width: four_line_rule()),
    ("The search program, free thinking, no foresight",
     lambda room, number, width: partial(search_player, width=width)),
    ("UNFAIR reference: the search program with foresight of the calls",
     lambda room, number, width: foresight(room, width)),
    ("Plan once at tick 0, then stand", lambda room, number, width: plan_once_then_stand(width)),
    ("Plan once at tick 0, then the fair simple rule", lambda room, number, width: plan_once_then_fair_simple(width)),
    ("A thinker at 3 s a thought that stands wherever it is", thinker(3, "stand")),
    ("A thinker at 3 s a thought that thinks only on the strip", thinker(3, "strip_only")),
    ("A thinker at 3 s a thought that keeps following its old plan", thinker(3, "keep_walking")),
    ("A thinker at 10 s a thought that stands wherever it is", thinker(10, "stand")),
    ("A thinker at 10 s a thought that thinks only on the strip", thinker(10, "strip_only")),
    ("A thinker at 10 s a thought that keeps following its old plan", thinker(10, "keep_walking")),
]


def report(rooms, width=WIDTH, show=print):
    """Play every player on every room in `rooms` ({room number: Room}); one plain line per player.
    Returns {wording: (scores, times caught)}."""
    results = {}
    for wording, make in PLAYERS:
        ends = [play(room, make(room, number, width)) for number, room in rooms.items()]
        scores, caught = [score(s) for s in ends], sum(s.caught for s in ends)
        results[wording] = (scores, caught)
        each = ", ".join(f"{value:.2f}" for value in scores)
        show(f"{wording}: mean score {sum(scores) / len(scores):.3f} over {len(scores)} room(s) ({each}). "
             f"Caught in {caught} of {len(ends)} run(s).")
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=3, help="how many rooms (more than 3 needs --allow-sweep)")
    ap.add_argument("--first-room", type=int, default=0, help="the number of the first room")
    ap.add_argument("--layout", choices=NAMES, help="one maze for all rooms; left out: room number modulo 5")
    ap.add_argument("--follower-ticks", type=int, default=6, choices=(5, 6, 7, 8), help="follower's ticks for a cell")
    ap.add_argument("--tie", default="random", help='"random", or a fixed order such as NESW or WSEN')
    ap.add_argument("--first-mover", default="follower", choices=("follower", "robot"))
    ap.add_argument("--contact", default="ends", choices=("ends", "blocks"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--called", type=int, default=4, help="how many of the 8 items are called during the run")
    ap.add_argument("--width", type=int, default=WIDTH, help="lines of play the search keeps at every tick")
    ap.add_argument("--allow-sweep", action="store_true", help="only after CR has said yes to the sweep")
    args = ap.parse_args(argv)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms asked for, and this file plays at most {MOST_ROOMS} without --allow-sweep.")
        print(REMINDER)
        return 2
    if args.rooms > MOST_ROOMS:
        print(REMINDER)
    numbers = range(args.first_room, args.first_room + args.rooms)
    rooms = {n: make_room(n, args.layout, args.bag, args.called, args.follower_ticks, tie=args.tie,
                          first=args.first_mover, contact=args.contact) for n in numbers}
    print(f"The follower in the maze, grid version. Rooms {numbers[0]} to {numbers[-1]}, mazes: "
          + ", ".join(NAMES[n % len(NAMES)] if args.layout is None else args.layout for n in numbers) + ".")
    print(f"Follower: {args.follower_ticks} ticks a cell (robot 4). Ties: {args.tie}. On one tick the {args.first_mover} "
          f"moves first. Contact {args.contact}. Bag {args.bag}. Items called during the run: {args.called} of 8. "
          f"Search width {args.width}.")
    print("Score: value on the strip at the end divided by the value of all items. Not a result: too few rooms.")
    began = time.perf_counter()
    report(rooms, args.width)
    print(f"Computing time: {time.perf_counter() - began:.0f} s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
