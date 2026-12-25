"""A small trial of the follower in the maze: every reference player on a few generated rooms, in plain lines.

Run from the repo root, with the project's Python (never bare `python`):
    python -m fastenough.design.maze_report --rooms 3 --follower-ticks 6 --tie random --contact ends
    python -m fastenough.design.maze_report --rooms 3 --follower-ticks 5 --out trial.csv
Follower speeds 5, 6, 7 and 8 ticks a cell can be asked for. --out writes one row for each player and room.

Which rooms (maze_rooms.make_room): 0 to 2 have been seen and are for trials like this one. 100 to 149 are the
measured rooms. 150 to 199 are kept back: this file refuses them unless --allow-kept-back is passed, which needs
the owner's word. The laptop is for tests and trials of at most 3 rooms. More rooms is a sweep: this file refuses it
unless --allow-sweep is passed, and a sweep needs the owner's yes first (what, where, how long).
No simulator and no AI model is used. One run of a room takes well under a second for a rule and a few seconds
for a player that searches.

Added after the second review of Dec 8, 2026 (no old row plays differently; old csv files lack the new columns):
    - Five columns at the end of --out, and the same counts at the end of every printed line. strip_ticks: ticks
      of the run the robot stood on the strip (while it steps it counts as on the cell it is leaving, as the
      rules do). thoughts, plans_dropped, fall_back_commands: what the player counted (maze_search.new_counts);
      empty for a player that makes no plan. charged_per: what this row's thinker is charged for, empty for a
      player that is not charged. The column `per` is the run's --per setting, on every row as before.
    - A thinker "that stops wherever it is, in an aisle too" is printed twice: charged once for every plan (this
      task's default) and once for every command (the falling object's default). --per moves the first of the
      two rows, as before; the other way is in the rows added at the end.
    - A row for maze_fast_cart.fast_cart_rule, a short rule written for a cart at 5 ticks a cell on rooms 0 to 2
      and the example room. It is not THE simple rule and no row is replaced by it.
"""

from __future__ import annotations

import argparse
import csv
import time
from functools import partial

from fastenough.design.maze_fast_cart import fast_cart_rule
from fastenough.design.maze_grid import play, unfair_calls
from fastenough.design.maze_players import MARGIN, built_simple, fair_rule, random_play
from fastenough.design.maze_replayed import author_simple, four_line_rule, lure_rule
from fastenough.design.maze_rooms import LAYOUTS, NAMES, make_room
from fastenough.design.maze_search import (WIDTH, new_counts, plan, plan_once_then_fair_simple, plan_once_then_stand,
                                           search_player)
from fastenough.design.maze_thinking import PER, charged

MOST_ROOMS = 3
KEPT_BACK = range(150, 200)
REMINDER = ("Reminder: more than 3 rooms is a sweep. A sweep needs the owner's yes before it is started: "
            "say what will run, where, and for how long.")
FORESIGHT = "UNFAIR reference: the search program with foresight of the calls"
FROM_ROOM = ["follower_ticks", "robot_ticks", "run_ticks", "tie", "first", "contact", "bag"]  # as the room has them
COLUMNS = (["room", "layout", "player", "points", "total", "best_with_foresight", "caught", "end_tick", "commands",
            "seconds"] + FROM_ROOM + ["called", "follower", "time_scale", "margin", "per", "width"]
           + ["thoughts", "plans_dropped", "fall_back_commands", "strip_ticks", "charged_per"])
WHOSE = {"plan": "plan, this task's default", "command": "command, the falling object's default"}


def searching(width, room=None):
    """The search program as a fresh player that counts its thoughts (player.counts). With `room` it is UNFAIR:
    the search told the calls to come, an upper reference and not a player to compare as fair."""
    counts = new_counts()
    if room is None:
        player = partial(search_player, width=width, counts=counts)
    else:
        player = lambda obs: search_player(obs, width, foresight=True, calls=unfair_calls(room, obs["tick"]), counts=counts)
    player.counts = counts
    return player


def foresight(room, width):
    """UNFAIR: the search program told the calls to come. An upper reference, not a player to compare as fair."""
    return searching(width, room)


def players(margin=MARGIN, per="plan"):
    """The players of a trial as [(the line's wording, a function (room, room number, beam width) -> a fresh
    player for one run)]. margin: the safety margin of the three fair rules (the replayed rules keep the 2 cells
    of their scripts). per: what the thinkers that stand wherever they are are charged for (maze_thinking.py)."""
    def thinker(seconds, mode):
        return lambda room, number, width: charged(partial(plan, width=width), 10 * seconds, mode, per)

    fair, strict, near = fair_rule(margin), fair_rule(margin, home="direct"), fair_rule(margin, nearest=True)
    stops = lambda per: f"stops wherever it is, in an aisle too (charged once for every {WHOSE[per]})"
    other = [way for way in PER if way != per][0]
    other_way = lambda seconds: (f"A thinker at {seconds} s a thought that {stops(other)}",
                                 lambda room, number, width: charged(partial(plan, width=width), 10 * seconds, "stand", other))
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
         lambda room, number, width: searching(width)),
        (FORESIGHT, lambda room, number, width: foresight(room, width)),
        ("Plan once at tick 0, then stand", lambda room, number, width: plan_once_then_stand(width)),
        ("Plan once at tick 0, then the fair simple rule",
         lambda room, number, width: plan_once_then_fair_simple(width, fair)),
        (f"A thinker at 3 s a thought that {stops(per)}", thinker(3, "stand")),
        ("A thinker at 3 s a thought that thinks only on the strip", thinker(3, "strip_only")),
        ("A thinker at 3 s a thought that keeps following its old plan", thinker(3, "keep_walking")),
        (f"A thinker at 10 s a thought that {stops(per)}", thinker(10, "stand")),
        ("A thinker at 10 s a thought that thinks only on the strip", thinker(10, "strip_only")),
        ("A thinker at 10 s a thought that keeps following its old plan", thinker(10, "keep_walking")),
        ("A short rule written for a cart at 5 ticks a cell (NOT the simple rule; made on rooms 0 to 2 and the "
         "example room)", lambda room, number, width: fast_cart_rule),
        other_way(3), other_way(10),
    ]


PLAYERS = players()


def strip_ticks(room, log):
    """Ticks of a run that the robot stood on the strip, from the log of maze_grid.play. A step takes robot_ticks
    and the robot counts as on the cell it is leaving until the step is made, as in the rules (maze_grid._advance)."""
    maze, ticks = room.maze, 0
    for obs, (kind, arg), after in log:
        t, cell = obs["tick"], obs["robot"]
        goal = None if kind == "wait" else arg if kind == "go" else room.items[arg][0]
        for step_to in ([] if goal is None else maze.way(cell, goal, room.robot_tie)):
            if t + room.robot_ticks > after.t:
                break  # caught, or the run ended, before this step was made
            ticks += room.robot_ticks * (cell in maze.on_strip)
            t, cell = t + room.robot_ticks, step_to
        ticks += (after.t - t) * (cell in maze.on_strip)  # a wait, a pick, or a step that was not made
    return ticks


def one_run(room, player):
    """One run of a room as a row: points on the strip, the total of all items, caught, end tick, commands, seconds,
    and what was counted: the player's own counts (empty for a player that makes no plan) and the ticks on the strip."""
    log, began = [], time.perf_counter()
    end = play(room, player, log)
    worth = lambda numbers: sum(room.items[k][1] for k in numbers)
    counts = getattr(player, "counts", None) or dict.fromkeys(new_counts(), "")
    return {"points": worth(end.home), "total": worth(room.items), "caught": int(end.caught), "end_tick": end.t,
            "commands": len(log), "seconds": round(time.perf_counter() - began, 2), **counts,
            "strip_ticks": strip_ticks(room, log), "charged_per": getattr(player, "per", "")}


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
        counted = f" Ticks on the strip by room: {', '.join(str(run['strip_ticks']) for run in mine)}."
        if mine[0]["thoughts"] != "":
            counted += (" Thoughts / plans dropped / fall-back commands by room: " + ", ".join(
                f"{run['thoughts']} / {run['plans_dropped']} / {run['fall_back_commands']}" for run in mine) + ".")
        show(f"{wording}: {sum(run['points'] for run in mine)} of {sum(run['total'] for run in mine)} points, "
             f"mean score {sum(scores) / len(scores):.3f} over {len(scores)} room(s). By room: {each} "
             f"(best found with foresight: {', '.join(str(best) for best in ceiling)}). "
             f"Caught in {caught} of {len(mine)} run(s).{counted}")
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
    ap.add_argument("--allow-sweep", action="store_true", help="only after the owner has said yes to the sweep")
    ap.add_argument("--allow-kept-back", action="store_true", help="only after the owner has said the kept-back rooms may be played")
    args = ap.parse_args(argv)
    numbers = range(args.first_room, args.first_room + args.rooms)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms asked for, and this file plays at most {MOST_ROOMS} without --allow-sweep.")
        print(REMINDER)
        return 2
    if any(n in KEPT_BACK for n in numbers) and not args.allow_kept_back:
        print("Refused: rooms 150 to 199 are kept back and must not be played until the owner says so.")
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
          f"Margin of the fair rules {args.margin}. A standing thinker is charged for every {args.per}; "
          f"the other way of charging is in the rows added at the end.")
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
