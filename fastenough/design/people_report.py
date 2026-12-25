"""A small trial of "people walking through the room": every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.people_report --rooms 3
    python -m fastenough.design.people_report --rooms 3 --people 4 --out trial.csv
    python -m fastenough.design.people_report --rooms 3 --roster-hidden
    python -m fastenough.design.people_report --rooms 3 --step-aside
--people takes 0, 2, 4, 6 or 8 (6 is the default, 0 the control with nobody). --out writes one row for each player
and room. --search-seed names the search's stream of guesses (left out: the room number) and --futures says how
many futures it counts with; both are written to the file as they were really used. --step-aside turns on the
room setting of people_aside.py. --check count is the stored-command check as it was before Dec 8, 2026.
The players and their sentences are in people_cast.py.

Which rooms (people_rooms.make_room): 0 to 2 have been seen and are for trials like this one. 100 to 149 are the
measured rooms: this file refuses them unless --allow-sweep is passed. 150 to 199 are kept back: this file
refuses them unless --allow-kept-back is passed, which needs the owner's word. The laptop is for tests and trials of at
most 3 rooms. More rooms is a sweep: this file refuses it unless --allow-sweep is passed, and a sweep needs the owner's
yes first (what, where, how long). The function `report` itself plays whatever rooms it is handed.
No simulator and no AI model is used. One run takes well under a second for a rule, and 0.9 to 7.4 seconds for a
player that searches at width 40 (the reviewer's 48 runs of Dec 8, 2026; this laptop varies by a factor of two).
"""

from __future__ import annotations

import argparse
import csv
import time

from fastenough.design.maze_rooms import LAYOUTS, NAMES
from fastenough.design.people_cast import FORESIGHT, SEEDS, players
from fastenough.design.people_grid import RULES, points
from fastenough.design.people_view import play
from fastenough.design.people_rooms import LEVELS, make_room
from fastenough.design.people_search import CHECKS, FUTURES, WIDTH
from fastenough.design.people_thinking import PER, SEES

MOST_ROOMS = 3
MEASURED = range(100, 150)
KEPT_BACK = range(150, 200)
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs the owner's yes before it is started: "
            "say what will run, where, and for how long.")
COLUMNS = (["room", "layout", "player", "points", "points_before_cut", "value_home", "contacts", "total",
            "best_with_foresight", "end_tick", "commands", "seconds", "people", "bag", "run_ticks"] + list(RULES)
           + ["width", "futures", "search_seed", "think_ticks", "per", "sees", "check"])


def one_run(room, player):
    """One run of a room as a row: points, the points before the cut at 0 (value on the strip less the cost of
    contacts, which can be below 0), value on the strip, contacts, the total, end tick, commands, seconds."""
    log, began = [], time.perf_counter()
    end = play(room, player, log)
    worth = lambda numbers: sum(room.items[k][1] for k in numbers)
    return {"points": points(end), "points_before_cut": worth(end.home) - room.contact_cost * end.contacts,
            "value_home": worth(end.home), "contacts": end.contacts, "total": worth(room.items),
            "end_tick": end.t, "commands": len(log), "seconds": round(time.perf_counter() - began, 2)}


def report(rooms, width=WIDTH, show=print, rows=None, think=3, per="command", sees="start", futures=FUTURES,
           search_seed=None, check="worth"):
    """Play every player on every room in `rooms` ({room number: Room}); one plain line per player, with the
    points of each room out of the room's total and, beside them, the best found with foresight in that room (the
    points of the UNFAIR reference: a ceiling as far as it was found, not a proven one), the value brought home,
    the contacts, and the points before the cut at 0. Points: value on the strip less the cost of contacts, not
    below 0. After the rows of the search under SEEDS seeds, one line with the lowest and the highest sum.
    rows: a list to which one dict per player and room is added (the columns of --out).
    Returns {wording: (scores, contacts by room)}."""
    cast, results, sums = players(think, per, sees, futures, search_seed, check), {}, []
    reference = next(entry for entry in cast if entry.wording == FORESIGHT)  # played first: its points stand beside all
    runs = {FORESIGHT: [one_run(room, reference.make(room, number, width)) for number, room in rooms.items()]}
    ceiling = [run["points"] for run in runs[FORESIGHT]]
    for entry in cast:
        mine = runs.get(entry.wording) or [one_run(room, entry.make(room, number, width))
                                           for number, room in rooms.items()]
        for (number, room), run, best in zip(rooms.items(), mine, ceiling):
            if rows is not None:
                layout = next(name for name, drawing in LAYOUTS.items() if drawing == room.rows)
                rows.append({"room": number, "layout": layout, "player": entry.wording, **run,
                             "best_with_foresight": best, "people": len(room.people), "bag": room.bag,
                             "run_ticks": room.run_ticks, **{name: getattr(room, name) for name in RULES},
                             "width": width, "futures": entry.futures,
                             "search_seed": entry.seed(number) if entry.seed else "",
                             "think_ticks": 10 * think, "per": per, "sees": sees, "check": check})
        scores, contacts = [run["points"] / run["total"] for run in mine], [run["contacts"] for run in mine]
        results[entry.wording] = (scores, contacts)
        by_room = lambda key: ", ".join(str(run[key]) for run in mine)
        each = ", ".join(f"{run['points']} of {run['total']}" for run in mine)
        total, most = sum(run["points"] for run in mine), sum(run["total"] for run in mine)
        show(f"{entry.wording}: {total} of {most} points, "
             f"mean score {sum(scores) / len(scores):.3f} over {len(scores)} room(s). By room: {each} "
             f"(best found with foresight: {', '.join(str(best) for best in ceiling)}). "
             f"Value brought home by room: {by_room('value_home')}. Contacts by room: {by_room('contacts')}. "
             f"Points before the cut at 0, by room: {by_room('points_before_cut')}.")
        sums += [total] if entry.group == "seeds" else []
        if entry.group == "seeds" and len(sums) == SEEDS:
            show(f"The search under {SEEDS} seeds (the three rows above): lowest sum {min(sums)}, highest sum "
                 f"{max(sums)} of {most} points, mean score {min(sums) / most:.3f} to {max(sums) / most:.3f}.")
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
    ap.add_argument("--step-aside", action="store_true", help="the robot's body steps aside where it can "
                    "(people_aside.py). Not in the simulator today; whether the task uses it is the owner's choice")
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--width", type=int, default=WIDTH, help="lines of play the search keeps after every command")
    ap.add_argument("--futures", type=int, default=FUTURES, help="guessed futures every search counts with")
    ap.add_argument("--search-seed", help="names the search's stream of guesses; left out: the room number")
    ap.add_argument("--think", type=int, default=3, help="seconds a thinker's thought takes")
    ap.add_argument("--per", default="command", choices=PER, help="what a thinker that stands anywhere is charged for")
    ap.add_argument("--sees", default="start", choices=SEES, help="a standing thinker plans from what it sees at the "
                    "start of its thought, or at the end (the maze task's rule)")
    ap.add_argument("--check", default="worth", choices=CHECKS, help="how a stored command is checked before it is "
                    "given: worth (kept if still worth more than standing), or count (the check before Dec 8, 2026)")
    ap.add_argument("--out", metavar="FILE.csv", help="write one row for each player and room to this file")
    ap.add_argument("--allow-sweep", action="store_true", help="only after the owner has said yes to the sweep; also "
                    "needed for the measured rooms, 100 to 149")
    ap.add_argument("--allow-kept-back", action="store_true",
                    help="only after the owner has said the kept-back rooms may be played")
    args = ap.parse_args(argv)
    numbers = range(args.first_room, args.first_room + args.rooms)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms asked for, and this file plays at most {MOST_ROOMS} without --allow-sweep.")
        print(REMINDER)
        return 2
    if any(n in KEPT_BACK for n in numbers) and not args.allow_kept_back:
        print("Refused: rooms 150 to 199 are kept back and must not be played until the owner says so.")
        return 2
    if any(n in MEASURED for n in numbers) and not args.allow_sweep:
        print("Refused: rooms 100 to 149 are the measured rooms. They are played in the measured run only, which "
              "is a sweep: it needs the owner's yes and --allow-sweep. Rooms 0 to 2 are for trials.")
        return 2
    if args.rooms > MOST_ROOMS:
        print(REMINDER)
    rooms = {n: make_room(n, args.layout, args.people, args.bag, roster_shown=not args.roster_hidden,
                          contact_cost=args.contact_cost, tie_in_time=args.tie_in_time, first=args.first_mover,
                          step_aside=args.step_aside)
             for n in numbers}
    print(f"People walking through the room, grid version. Rooms {numbers[0]} to {numbers[-1]}, mazes: "
          + ", ".join(NAMES[n % len(NAMES)] if args.layout is None else args.layout for n in numbers) + ".")
    roster = "hidden until each person comes in" if args.roster_hidden else "shown from tick 0"
    seed = "the room number" if args.search_seed is None else f"'{args.search_seed} room N'"
    print(f"People in a run: {args.people}. Roster {roster}. "
          f"A contact costs {args.contact_cost}. A person stepping in as the robot steps out: {args.tie_in_time}. "
          f"The robot looks after the {args.first_mover} have stepped. Bag {args.bag}. Search width {args.width}, "
          f"{args.futures} guessed futures, seed {seed}. A thought takes {args.think} s; a standing thinker is "
          f"charged for every {args.per} and plans from what it sees at the {args.sees} of a thought. A stored "
          f"command is checked by '{args.check}'.")
    if args.step_aside:
        print("Step aside: ON. The robot's body steps aside by itself where a side cell is free (people_aside.py). "
              "Not the task as built; the simulator cannot do it today; whether the task uses it is the owner's choice. "
              "The row nearest the doc's 'Reflex alone' is then the built simple rule: its body steps aside and "
              "it plans no way round anybody.")
    else:
        print("Step aside: off. Nobody steps aside; a head-on meeting in an aisle is a contact.")
    print("Points: value on the strip at the end less the cost of contacts, not below 0, out of the value of all "
          "items in the room. Score: points divided by that total. Best found with foresight: the points of the "
          "UNFAIR reference in that room. Points before the cut at 0 can be below 0: read random play by them.")
    if args.rooms <= MOST_ROOMS:
        print("Not a result: too few rooms.")
    began, rows = time.perf_counter(), []
    report(rooms, args.width, rows=rows, think=args.think, per=args.per, sees=args.sees, futures=args.futures,
           search_seed=args.search_seed, check=args.check)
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
