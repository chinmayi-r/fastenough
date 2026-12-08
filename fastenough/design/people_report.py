"""A small trial of "people walking through the room": every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.people_report --rooms 3
    python -m fastenough.design.people_report --rooms 3 --people 4 --out trial.csv
    python -m fastenough.design.people_report --rooms 3 --roster-hidden
--people takes 0, 2, 4, 6 or 8 (6 is the default, 0 the control with nobody). --out writes one row for each player
and room.

Which rooms (people_rooms.make_room): 0 to 2 have been seen and are for trials like this one. 100 to 149 are the
measured rooms. 150 to 199 are kept back: this file refuses them unless --allow-kept-back is passed, which needs
CR's word. The laptop is for tests and trials of at most 3 rooms. More rooms is a sweep: this file refuses it
unless --allow-sweep is passed, and a sweep needs CR's yes first (what, where, how long).
No simulator and no AI model is used. One run takes well under a second for a rule and about a second for a
player that searches.
"""

from __future__ import annotations

import argparse
import csv
import time

from fastenough.design.maze_rooms import LAYOUTS, NAMES
from fastenough.design.people_grid import RULES, points
from fastenough.design.people_view import play, unfair_people
from fastenough.design.people_players import (built_simple, fair_simple, random_play, script_short, script_simple,
                                              short_rule)
from fastenough.design.people_rooms import LEVELS, make_room
from fastenough.design.people_search import FUTURES, WIDTH, Search, plan_once_then_fair_simple, search_player
from fastenough.design.people_thinking import PER, SEES, charged

MOST_ROOMS = 3
KEPT_BACK = range(150, 200)
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs CR's yes before it is started: "
            "say what will run, where, and for how long.")
FORESIGHT = "UNFAIR reference: the search program with foresight (told every pick length, and the roster if hidden)"
COLUMNS = (["room", "layout", "player", "points", "value_home", "contacts", "total", "best_with_foresight", "end_tick",
            "commands", "seconds", "people", "bag", "run_ticks"] + list(RULES)
           + ["width", "futures", "think_ticks", "per", "sees"])


def players(think=3, per="command", sees="start"):
    """The players of a trial as [(the line's wording, a function (room, room number, beam width) -> a fresh
    player for one run)]. think: seconds a thought takes. per, sees: see people_thinking.py."""
    ticks = 10 * think

    def thinker(mode):
        return lambda room, number, width: charged(Search(number, width), ticks, mode, per, sees)

    return [
        ("Random play", lambda room, number, width: random_play(number)),
        ("The built simple rule (most valuable item, then home; it does not look at people)",
         lambda room, number, width: built_simple),
        ("THE simple rule: the paper's fair simple rule (fixed; each of its three counts by its own clock)",
         lambda room, number, width: fair_simple),
        ("The paper's best short rule (most value per second; waits at the door nearest the best item left)",
         lambda room, number, width: short_rule),
        ("For comparison, the fair simple rule with the paper script's count", lambda room, number, width: script_simple),
        ("For comparison, the short rule with the paper script's count", lambda room, number, width: script_short),
        ("The search program, free thinking, no foresight", lambda room, number, width: search_player(number, width)),
        (FORESIGHT, lambda room, number, width: search_player(number, width, foresight=True, truth=unfair_people(room))),
        ("Plan once at tick 0 with a free thought, then the fair simple rule",
         lambda room, number, width: plan_once_then_fair_simple(number, width)),
        (f"One thought of {think} s at tick 0, then its plan, then the fair simple rule",
         lambda room, number, width: plan_once_then_fair_simple(number, width, think_ticks=ticks)),
        (f"A thinker at {think} s a thought that stands wherever it is (charged for every {per})", thinker("stand")),
        (f"A thinker at {think} s a thought that thinks only on the strip", thinker("strip_only")),
        (f"A thinker at {think} s a thought that keeps following its old plan", thinker("keep_walking")),
    ]


def one_run(room, player):
    """One run of a room as a row: points, value on the strip, contacts, the total, end tick, commands, seconds."""
    log, began = [], time.perf_counter()
    end = play(room, player, log)
    worth = lambda numbers: sum(room.items[k][1] for k in numbers)
    return {"points": points(end), "value_home": worth(end.home), "contacts": end.contacts, "total": worth(room.items),
            "end_tick": end.t, "commands": len(log), "seconds": round(time.perf_counter() - began, 2)}


def report(rooms, width=WIDTH, show=print, rows=None, think=3, per="command", sees="start"):
    """Play every player on every room in `rooms` ({room number: Room}); one plain line per player, with the
    points of each room out of the room's total and, beside them, the best found with foresight in that room (the
    points of the UNFAIR reference: a ceiling as far as it was found, not a proven one), and the contacts of each
    run. Points: value on the strip less the cost of contacts, not below 0.
    rows: a list to which one dict per player and room is added (the columns of --out).
    Returns {wording: (scores, contacts by room)}."""
    cast, results = players(think, per, sees), {}
    reference = dict(cast)[FORESIGHT]  # played first, so that its points can stand beside every player
    runs = {FORESIGHT: [one_run(room, reference(room, number, width)) for number, room in rooms.items()]}
    ceiling = [run["points"] for run in runs[FORESIGHT]]
    for wording, make in cast:
        mine = runs.get(wording) or [one_run(room, make(room, number, width)) for number, room in rooms.items()]
        for (number, room), run, best in zip(rooms.items(), mine, ceiling):
            if rows is not None:
                layout = next(name for name, drawing in LAYOUTS.items() if drawing == room.rows)
                rows.append({"room": number, "layout": layout, "player": wording, **run, "best_with_foresight": best,
                             "people": len(room.people), "bag": room.bag, "run_ticks": room.run_ticks,
                             **{name: getattr(room, name) for name in RULES}, "width": width, "futures": FUTURES,
                             "think_ticks": 10 * think, "per": per, "sees": sees})
        scores, contacts = [run["points"] / run["total"] for run in mine], [run["contacts"] for run in mine]
        results[wording] = (scores, contacts)
        each = ", ".join(f"{run['points']} of {run['total']}" for run in mine)
        show(f"{wording}: {sum(run['points'] for run in mine)} of {sum(run['total'] for run in mine)} points, "
             f"mean score {sum(scores) / len(scores):.3f} over {len(scores)} room(s). By room: {each} "
             f"(best found with foresight: {', '.join(str(best) for best in ceiling)}). "
             f"Contacts by room: {', '.join(str(n) for n in contacts)}.")
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=3, help="how many rooms (more than 3 needs --allow-sweep)")
    ap.add_argument("--first-room", type=int, default=0, help="the number of the first room")
    ap.add_argument("--layout", choices=NAMES, help="one maze for all rooms; left out: room number modulo 5")
    ap.add_argument("--people", type=int, default=6, choices=(0,) + LEVELS, help="how many people come in during a run")
    ap.add_argument("--roster-hidden", action="store_true", help="each person is shown only from the tick they come in")
    ap.add_argument("--contact-cost", type=int, default=2, help="points taken off for each contact")
    ap.add_argument("--tie-in-time", default="contact", choices=("contact", "clear"),
                    help="a person steps in on the tick the robot steps out: a contact, or clear (the paper)")
    ap.add_argument("--first-mover", default="people", choices=("people", "robot"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--width", type=int, default=WIDTH, help="lines of play the search keeps after every command")
    ap.add_argument("--think", type=int, default=3, help="seconds a thinker's thought takes")
    ap.add_argument("--per", default="command", choices=PER, help="what a thinker that stands anywhere is charged for")
    ap.add_argument("--sees", default="start", choices=SEES, help="a standing thinker plans from what it sees at the "
                    "start of its thought, or at the end (the maze task's rule)")
    ap.add_argument("--out", metavar="FILE.csv", help="write one row for each player and room to this file")
    ap.add_argument("--allow-sweep", action="store_true", help="only after CR has said yes to the sweep")
    ap.add_argument("--allow-kept-back", action="store_true",
                    help="only after CR has said the kept-back rooms may be played")
    args = ap.parse_args(argv)
    numbers = range(args.first_room, args.first_room + args.rooms)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms asked for, and this file plays at most {MOST_ROOMS} without --allow-sweep.")
        print(REMINDER)
        return 2
    if any(n in KEPT_BACK for n in numbers) and not args.allow_kept_back:
        print("Refused: rooms 150 to 199 are kept back and must not be played until CR says so.")
        return 2
    if args.rooms > MOST_ROOMS:
        print(REMINDER)
    rooms = {n: make_room(n, args.layout, args.people, args.bag, roster_shown=not args.roster_hidden,
                          contact_cost=args.contact_cost, tie_in_time=args.tie_in_time, first=args.first_mover)
             for n in numbers}
    print(f"People walking through the room, grid version. Rooms {numbers[0]} to {numbers[-1]}, mazes: "
          + ", ".join(NAMES[n % len(NAMES)] if args.layout is None else args.layout for n in numbers) + ".")
    roster = "hidden until each person comes in" if args.roster_hidden else "shown from tick 0"
    print(f"People in a run: {args.people}. Roster {roster}. "
          f"A contact costs {args.contact_cost}. A person stepping in as the robot steps out: {args.tie_in_time}. "
          f"The robot looks after the {args.first_mover} have stepped. Bag {args.bag}. Search width {args.width}, "
          f"{FUTURES} guessed futures. A thought takes {args.think} s; a standing thinker is charged for every "
          f"{args.per} and plans from what it sees at the {args.sees} of a thought.")
    print("Points: value on the strip at the end less the cost of contacts, not below 0, out of the value of all "
          "items in the room. Score: points divided by that total. Best found with foresight: the points of the "
          "UNFAIR reference in that room.")
    if args.rooms <= MOST_ROOMS:
        print("Not a result: too few rooms.")
    began, rows = time.perf_counter(), []
    report(rooms, args.width, rows=rows, think=args.think, per=args.per, sees=args.sees)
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
