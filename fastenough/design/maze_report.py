"""A small trial of the follower in the maze: every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.maze_report --rooms 3 --follower-ticks 6 --tie random --contact ends
    python -m fastenough.design.maze_report --rooms 3 --follower-ticks 5 --out trial.csv
Follower speeds 5, 6, 7 and 8 ticks a cell can be asked for. --out writes one row for each player and room.

Which rooms (maze_rooms.make_room): 0 to 2 have been seen and are for trials like this one. 100 to 149 are the
measured rooms. 150 to 199 are kept back: this file refuses them unless --allow-kept-back is passed, which needs
CR's word. The laptop is for tests and trials of at most 3 rooms. More rooms is a sweep: this file refuses it
unless --allow-sweep is passed, and a sweep needs CR's yes first (what, where, how long).
No simulator and no AI model is used. One run of a room takes well under a second for a rule and a few seconds
for a player that searches.
"""

from __future__ import annotations

import argparse
import csv
import time
from functools import partial

from fastenough.design.maze_grid import play, unfair_calls
from fastenough.design.maze_players import MARGIN, built_simple, fair_rule, random_play
from fastenough.design.maze_replayed import author_simple, four_line_rule, lure_rule
from fastenough.design.maze_rooms import LAYOUTS, NAMES, make_room
from fastenough.design.maze_search import WIDTH, plan, plan_once_then_fair_simple, plan_once_then_stand, search_player
from fastenough.design.maze_thinking import PER, charged

MOST_ROOMS = 3
KEPT_BACK = range(150, 200)
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs CR's yes before it is started: "
            "say what will run, where, and for how long.")
FORESIGHT = "UNFAIR reference: the search program with foresight of the calls"
FROM_ROOM = ["follower_ticks", "robot_ticks", "run_ticks", "tie", "first", "contact", "bag"]  # as the room has them
COLUMNS = (["room", "layout", "player", "points", "total", "best_with_foresight", "caught", "end_tick", "commands",
            "seconds"] + FROM_ROOM + ["called", "follower", "time_scale", "margin", "per", "width"])


def foresight(room, width):
    """UNFAIR: the search program told the calls to come. An upper reference, not a player to compare as fair."""
    return lambda obs: search_player(obs, width, foresight=True, calls=unfair_calls(room, obs["tick"]))


def players(margin=MARGIN, per="plan"):
    """The players of a trial as [(the line's wording, a function (room, room number, beam width) -> a fresh
    player for one run)]. margin: the safety margin of the three fair rules (the replayed rules keep the 2 cells
    of their scripts). per: what the thinkers that stand wherever they are are charged for (maze_thinking.py)."""
    def thinker(seconds, mode):
        return lambda room, number, width: charged(partial(plan, width=width), 10 * seconds, mode, per)

    fair, strict, near = fair_rule(margin), fair_rule(margin, home="direct"), fair_rule(margin, nearest=True)
    stands = f"stands wherever it is (charged for every {per})"
    simple = ("THE simple rule: the fair simple rule" if margin == MARGIN else
              f"The fair simple rule with a margin of {margin} cells, which is NOT the simple rule's {MARGIN}")
    return [
        ("Random play", lambda room, number, width: random_play(number)),
        ("The built simple rule (most valuable item, then home; it does not look at the follower)",
         lambda room, number, width: built_simple),
        (simple + " (fixed; two doors, the follower counted in its clock check)", lambda room, number, width: fair),
        ("The fair simple rule with the stricter clock check (a door must be reachable by one direct walk)",
         lambda room, number, width: strict),
        ("Nearest safe item first", lambda room, number, width: near),
        ("The design author's simple rule, as the author's script played it",
         lambda room, number, width: author_simple),
        ("The design author's lure rule, as the author's script played it", lambda room, number, width: lure_rule()),
        ("The attacker's four-line rule, as the attacker's script played it",
         lambda room, number, width: four_line_rule()),
        ("The search program, free thinking, no foresight",
         lambda room, number, width: partial(search_player, width=width)),
        (FORESIGHT, lambda room, number, width: foresight(room, width)),
        ("Plan once at tick 0, then stand", lambda room, number, width: plan_once_then_stand(width)),
        ("Plan once at tick 0, then the fair simple rule",
         lambda room, number, width: plan_once_then_fair_simple(width, fair)),
        (f"A thinker at 3 s a thought that {stands}", thinker(3, "stand")),
        ("A thinker at 3 s a thought that thinks only on the strip", thinker(3, "strip_only")),
        ("A thinker at 3 s a thought that keeps following its old plan", thinker(3, "keep_walking")),
        (f"A thinker at 10 s a thought that {stands}", thinker(10, "stand")),
        ("A thinker at 10 s a thought that thinks only on the strip", thinker(10, "strip_only")),
        ("A thinker at 10 s a thought that keeps following its old plan", thinker(10, "keep_walking")),
    ]


PLAYERS = players()


def one_run(room, player):
    """One run of a room as a row: points on the strip, the total of all items, caught, end tick, commands, seconds."""
    log, began = [], time.perf_counter()
    end = play(room, player, log)
    worth = lambda numbers: sum(room.items[k][1] for k in numbers)
    return {"points": worth(end.home), "total": worth(room.items), "caught": int(end.caught), "end_tick": end.t,
            "commands": len(log), "seconds": round(time.perf_counter() - began, 2)}


def report(rooms, width=WIDTH, show=print, rows=None, margin=MARGIN, per="plan", time_scale=1):
    """Play every player on every room in `rooms` ({room number: Room}); one plain line per player, with the
    points of each room out of the room's total and, beside them, the best found with foresight in that room (the
    points of the UNFAIR reference: a ceiling as far as it was found, not a proven one).
    rows: a list to which one dict per player and room is added (the columns of --out).
    Returns {wording: (scores, times caught)}."""
    cast, results = players(margin, per), {}
    reference = dict(cast)[FORESIGHT]  # played first, so that its points can stand beside every player
    runs = {FORESIGHT: [one_run(room, reference(room, number, width)) for number, room in rooms.items()]}
    ceiling = [run["points"] for run in runs[FORESIGHT]]
    for wording, make in cast:
        mine = runs.get(wording) or [one_run(room, make(room, number, width)) for number, room in rooms.items()]
        for (number, room), run, best in zip(rooms.items(), mine, ceiling):
            if rows is not None:
                layout = next(name for name, drawing in LAYOUTS.items() if drawing == room.rows)
                rows.append({"room": number, "layout": layout, "player": wording, **run, "best_with_foresight": best,
                             **{name: getattr(room, name) for name in FROM_ROOM},
                             "called": sum(item[2] > 0 for item in room.items.values()),
                             "follower": int(room.follower is not None), "time_scale": time_scale,
                             "margin": margin, "per": per, "width": width})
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
    ap.add_argument("--layout", choices=NAMES, help="one maze for all rooms; left out: room number modulo 5")
    ap.add_argument("--follower-ticks", type=int, default=6, choices=(5, 6, 7, 8), help="follower's ticks for a cell")
    ap.add_argument("--tie", default="random", help='"random", or a fixed order such as NESW or WSEN')
    ap.add_argument("--first-mover", default="follower", choices=("follower", "robot"))
    ap.add_argument("--contact", default="ends", choices=("ends", "blocks"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--called", type=int, default=4, help="how many of the 8 items are called during the run")
    ap.add_argument("--width", type=int, default=WIDTH, help="lines of play the search keeps at every tick")
    ap.add_argument("--time-scale", type=int, default=1, help="the time dial: every duration of the room times this "
                    "(thoughts and the players' waits stay as they are)")
    ap.add_argument("--no-follower", action="store_true", help="the control: no follower in the room")
    ap.add_argument("--margin", type=int, default=MARGIN, choices=(1, 2, 3),
                    help="safety margin in cells of the three fair rules (2 is THE simple rule's)")
    ap.add_argument("--per", default="plan", choices=PER, help="what a thinker that stands anywhere is charged for")
    ap.add_argument("--out", metavar="FILE.csv", help="write one row for each player and room to this file")
    ap.add_argument("--allow-sweep", action="store_true", help="only after CR has said yes to the sweep")
    ap.add_argument("--allow-kept-back", action="store_true", help="only after CR has said the kept-back rooms may be played")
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
    rooms = {n: make_room(n, args.layout, args.bag, args.called, args.follower_ticks, args.time_scale,
                          not args.no_follower, tie=args.tie, first=args.first_mover, contact=args.contact)
             for n in numbers}
    print(f"The follower in the maze, grid version. Rooms {numbers[0]} to {numbers[-1]}, mazes: "
          + ", ".join(NAMES[n % len(NAMES)] if args.layout is None else args.layout for n in numbers) + ".")
    print((f"Follower: {args.follower_ticks} ticks a cell (robot 4). " if not args.no_follower else "NO FOLLOWER. ")
          + f"Ties: {args.tie}. On one tick the {args.first_mover} moves first. Contact {args.contact}. Bag {args.bag}. "
          f"Items called during the run: {args.called} of 8. Search width {args.width}. Time scale {args.time_scale}. "
          f"Margin of the fair rules {args.margin}. A standing thinker is charged for every {args.per}.")
    print("Points: value on the strip at the end, out of the value of all items in the room. Score: points divided "
          "by that total. Best found with foresight: what the UNFAIR reference reached in that room.")
    if args.rooms <= MOST_ROOMS:
        print("Not a result: too few rooms.")
    began, rows = time.perf_counter(), []
    report(rooms, args.width, rows=rows, margin=args.margin, per=args.per, time_scale=args.time_scale)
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
