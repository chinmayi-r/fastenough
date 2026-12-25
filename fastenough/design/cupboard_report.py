"""A small trial of the hidden cupboards: every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.cupboard_report --rooms 3 --clock cart --follower-ticks 5
    python -m fastenough.design.cupboard_report --rooms 3 --clock short_run --out trial.csv
--clock says which clock lies under the idea (cupboard_grid.py): "cart" (the default) or "short_run".
--out writes one row for each player and room.

Which rooms (cupboard_rooms.make_room): 0 to 2 have been seen and are for trials like this one. 100 to 149 are the
measured rooms. 150 to 199 are kept back: this file refuses them, and has no switch to allow them. The laptop is
for tests and trials of at most 3 rooms. More rooms is a sweep: this file refuses it unless --allow-sweep is
passed, and a sweep needs the owner's yes first (what, where, how long).
No simulator and no AI model is used. One run takes well under a second for a rule and a few seconds for a
player that searches. The builder's laptop, rooms 0 to 2, all ten players: 41 s with the cart, 7 s without.
"""

from __future__ import annotations

import argparse
import csv
import time
from functools import partial

from fastenough.design.cupboard_grid import CLOCKS, play, unfair_truth
from fastenough.design.cupboard_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.cupboard_rooms import make_room
from fastenough.design.cupboard_search import FILLINGS, WIDTH, plan, plan_once_then_fair_simple, search_player
from fastenough.design.cupboard_thinking import PER, charged
from fastenough.design.maze_rooms import LAYOUTS, NAMES

MOST_ROOMS = 3
KEPT_BACK = range(150, 200)
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs the owner's yes before it is started: "
            "say what will run, where, and for how long.")
FORESIGHT = "UNFAIR reference: the search program told what every cupboard holds"
FROM_ROOM = ["clock", "follower_ticks", "robot_ticks", "open_ticks", "pick_ticks", "run_ticks", "tie", "first",
             "contact", "bag"]  # as the room has them
COLUMNS = (["room", "layout", "player", "points", "total", "best_with_foresight", "caught", "end_tick", "commands",
            "opened", "seconds"] + FROM_ROOM + ["width", "fillings", "think_seconds", "per"])


def refusal(numbers, allow_sweep=False):
    """Why these room numbers may not be played, as a line to print; None if they may."""
    if any(number in KEPT_BACK for number in numbers):
        return "Refused: rooms 150 to 199 are kept back and must not be played until the owner says so."
    if len(numbers) > MOST_ROOMS and not allow_sweep:
        return (f"Refused: {len(numbers)} rooms asked for, and this file plays at most {MOST_ROOMS} "
                "without --allow-sweep.")
    return None


def players(think_seconds=3, per="plan"):
    """The players of a trial as [(the line's wording, a function (room, room number, width, fillings) -> a fresh
    player for one run)]. Only the UNFAIR reference is handed the room, by this file and by nothing else."""
    def thinker(mode):
        return lambda room, number, width, fillings: charged(partial(plan, width=width, fillings=fillings),
                                                             10 * think_seconds, mode, per)

    slow = f"A thinker at {think_seconds} s a thought that"
    return [
        ("Random play", lambda room, number, width, fillings: random_play(number)),
        ("The built simple rule, the old reflex, for information (it believes the list and ignores the cart)",
         lambda room, number, width, fillings: built_simple),
        ("THE simple rule: the fair simple rule (listed value times the chance of being full, if safe now)",
         lambda room, number, width, fillings: fair_simple),
        ("The paper's best short rule (the most count per tick of walking, opening and picking, if safe now)",
         lambda room, number, width, fillings: short_rule),
        ("The search program, free thinking, no foresight",
         lambda room, number, width, fillings: search_player(width, fillings)),
        (FORESIGHT, lambda room, number, width, fillings: search_player(width, fillings, unfair_truth(room))),
        ("Plan once at tick 0, then the fair simple rule",
         lambda room, number, width, fillings: plan_once_then_fair_simple(width, fillings)),
        (f"{slow} stands wherever it is (charged for every {per})", thinker("stand")),
        (f"{slow} thinks only on the strip", thinker("strip_only")),
        (f"{slow} keeps following its old plan", thinker("keep_walking")),
    ]


def one_run(room, player):
    """One run of a room as a row: points on the strip, the value really in the room, caught, end tick, commands,
    cupboards opened, seconds of computing."""
    log, began = [], time.perf_counter()
    end = play(room, player, log)
    worth = lambda numbers: sum(room.cupboards[k][1] for k in numbers)
    return {"points": worth(end.home), "total": worth(k for k in room.full if room.full[k]),
            "caught": int(end.caught), "end_tick": end.t, "commands": len(log),
            "opened": sum(was is not None for was in end.seen), "seconds": round(time.perf_counter() - began, 2)}


def report(rooms, width=WIDTH, fillings=FILLINGS, show=print, rows=None, think_seconds=3, per="plan",
           allow_sweep=False):
    """Play every player on every room in `rooms` ({room number: Room}); one plain line per player, with the
    points of each room out of the value really in it and, beside them, the best found with foresight in that
    room (the points of the UNFAIR reference: a ceiling as far as it was found, not a proven one).
    rows: a list to which one dict per player and room is added (the columns of --out).
    Raises ValueError for kept-back rooms and for a sweep without allow_sweep.
    Returns {wording: (scores, times caught)}."""
    refused = refusal(list(rooms), allow_sweep)
    if refused:
        raise ValueError(refused)
    cast, results = players(think_seconds, per), {}
    reference = dict(cast)[FORESIGHT]  # played first, so that its points can stand beside every player
    runs = {FORESIGHT: [one_run(room, reference(room, number, width, fillings)) for number, room in rooms.items()]}
    ceiling = [run["points"] for run in runs[FORESIGHT]]
    for wording, make in cast:
        mine = runs.get(wording) or [one_run(room, make(room, number, width, fillings))
                                     for number, room in rooms.items()]
        for (number, room), run, best in zip(rooms.items(), mine, ceiling):
            if rows is not None:
                layout = next((name for name, drawing in LAYOUTS.items() if drawing == room.rows), "")
                rows.append({"room": number, "layout": layout, "player": wording, **run, "best_with_foresight": best,
                             **{name: getattr(room, name) for name in FROM_ROOM}, "width": width,
                             "fillings": fillings, "think_seconds": think_seconds, "per": per})
        scores, caught = [run["points"] / run["total"] for run in mine], sum(run["caught"] for run in mine)
        results[wording] = (scores, caught)
        each = ", ".join(f"{run['points']} of {run['total']}" for run in mine)
        show(f"{wording}: {sum(run['points'] for run in mine)} of {sum(run['total'] for run in mine)} points, "
             f"mean score {sum(scores) / len(scores):.3f} over {len(scores)} room(s). By room: {each} "
             f"(best found with foresight: {', '.join(str(best) for best in ceiling)}). "
             f"Caught in {caught} of {len(mine)} run(s).")
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=3, help="how many rooms (more than 3 needs --allow-sweep)")
    ap.add_argument("--first-room", type=int, default=0, help="the number of the first room")
    ap.add_argument("--clock", default="cart", choices=sorted(CLOCKS), help="the clock under the idea")
    ap.add_argument("--follower-ticks", type=int, default=5, choices=(5, 6, 7, 8), help="the cart's ticks for a cell")
    ap.add_argument("--layout", choices=NAMES, help="one maze for all rooms; left out: room number modulo 5")
    ap.add_argument("--tie", default="random", help='"random", or a fixed order such as NESW or WSEN')
    ap.add_argument("--first-mover", default="follower", choices=("follower", "robot"))
    ap.add_argument("--contact", default="ends", choices=("ends", "blocks"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--width", type=int, default=WIDTH, help="lines of play the search keeps at every depth")
    ap.add_argument("--fillings", type=int, default=FILLINGS, help="guesses of the cupboards the search plans over")
    ap.add_argument("--think-seconds", type=int, default=3, help="seconds one thought of a thinker takes")
    ap.add_argument("--per", default="plan", choices=PER, help="what a thinker that stands anywhere is charged for")
    ap.add_argument("--out", metavar="FILE.csv", help="write one row for each player and room to this file")
    ap.add_argument("--allow-sweep", action="store_true", help="only after the owner has said yes to the sweep")
    args = ap.parse_args(argv)
    numbers = list(range(args.first_room, args.first_room + args.rooms))
    refused = refusal(numbers, args.allow_sweep)
    if refused or not numbers:
        print(refused or "Refused: no room asked for.")
        print(REMINDER)
        return 2
    if args.rooms > MOST_ROOMS:
        print(REMINDER)
    rooms = {n: make_room(n, args.clock, args.layout, args.bag, args.follower_ticks, tie=args.tie,
                          first=args.first_mover, contact=args.contact) for n in numbers}
    print(f"The hidden cupboards, grid version. Rooms {numbers[0]} to {numbers[-1]}, mazes: "
          + ", ".join(NAMES[n % len(NAMES)] if args.layout is None else args.layout for n in numbers) + ".")
    print((f"Clock: the cart, {args.follower_ticks} ticks a cell (robot 4), contact {args.contact}, ties {args.tie}, "
           f"on one tick the {args.first_mover} moves first. " if args.clock == "cart" else
           "Clock: NO CART, only the end of the run. ") + f"A run lasts {CLOCKS[args.clock]} ticks. Bag {args.bag}. "
          f"Opening 10 ticks, picking 10. The search plans over {args.fillings} guesses, {args.width} lines kept. "
          f"A thought takes {args.think_seconds} s; a standing thinker is charged for every {args.per}.")
    print("Points: value on the strip at the end, out of the value really in the room. Score: points divided by "
          "that. Best found with foresight: what the UNFAIR reference reached in that room.")
    if args.rooms <= MOST_ROOMS:
        print("Not a result: too few rooms.")
    began, rows = time.perf_counter(), []
    report(rooms, args.width, args.fillings, rows=rows, think_seconds=args.think_seconds, per=args.per,
           allow_sweep=args.allow_sweep)
    above = sorted({row["room"] for row in rows if row["points"] > row["best_with_foresight"]})
    if above:
        print(f"In room(s) {above} a player scored above the foresight reference: it is not the ceiling there.")
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Wrote {len(rows)} rows to {args.out}.")
    print(f"Computing time: {time.perf_counter() - began:.0f} s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
