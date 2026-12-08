"""A small report on the bench task (idea 6): every player on a few rooms, in plain lines. No simulator, no model.

Run:  python -m fastenough.design.bench_report --rooms 3                  (all defaults: version 2, auto_grab on)
      python -m fastenough.design.bench_report --rooms 3 --take-early     (version 1: the doc as worded)
      python -m fastenough.design.bench_report --rooms 3 --no-auto-grab   (the player must give the grab itself)
      python -m fastenough.design.bench_report --rooms 3 --no-auto-grab --pair-overlap 1.0
      python -m fastenough.design.bench_report --rooms 3 --first 100      (rooms 100 to 102)
      add --only TEXT to play only the rows whose name holds TEXT (to keep one run short)

It plays at most 3 rooms. More is a sweep, and sweeps need CR's yes: only then add --allow-sweep.
Rooms 0 to 2 are for smoke trials only; which numbers to measure on is in bench_rooms.make_room's text.

For each player it prints the mean score over the rooms, how many flasks it caught while they wobbled of how many
wobbled on the bench, the score in each room, and the real time the player took per question in milliseconds
(measured on this machine; the "thought" some players are charged is a number of ticks of the run, not this time).

The two search settings printed (bench_search.search_player lists what each word means):
  search A   4 futures drawn new at every search, searching at every question. Today's default, kept so that old
             numbers reproduce. The review found it the weakest setting it tried.
  search B   8 futures fixed per run, searching every 2 s while it stands.
Neither is chosen for a measured run: that choice is to be written down before the run.
"""

from __future__ import annotations

import argparse
import time

from fastenough.design.bench_grid import make_room, play
from fastenough.design.bench_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.bench_search import search_player
from fastenough.design.bench_thinking import charged, plan_once_then_fair_simple

MOST_ROOMS = 3
SEARCH_A = {"futures": 4, "fixed": False, "rethink": 1}
SEARCH_B = {"futures": 8, "fixed": True, "rethink": 20}
LEGEND = ("Search A = 4 futures drawn new at every search, searching at every question (today's default). "
          "Search B = 8 futures fixed per run, searching every 2 s while it stands. Seed of every search = the room number.\n"
          "THE simple rule is CR's choice and is not made: the fair simple rule (the reviewer's reading) and the short rule "
          "(the paper's best short rule) are both printed. The built simple rule is the old reflex, for information only.\n"
          "\"Knows it is slow\" = in its inner model every answer costs the thought's ticks, the robot standing. When it "
          "keeps going it also plans from where its old list will have put it, and its list opens with no \"go\" or short "
          "wait; its inner model is still the standing one there, an approximation.")


def players(room_number: int, think: int, random_plays: int) -> list:
    """(name, [a new player for each play of this room], unfair). Every search player is made new for every game.
    unfair is given to bench_grid.play by this report; the word UNFAIR in a printed name comes from it."""
    a = lambda **more: search_player(seed=room_number, **SEARCH_A, **more)
    slow = f"{think} ticks a thought"
    return [
        (f"random play ({random_plays} plays a room)", [random_play(f"{room_number} play {i}") for i in range(random_plays)], False),
        ("built simple rule (old reflex, for information)", [built_simple], False),
        ("fair simple rule", [fair_simple], False),
        ("short rule", [short_rule], False),
        ("search A", [a()], False),
        ("search B", [search_player(seed=room_number, **SEARCH_B)], False),
        ("plan once (the thought costs nothing), then the fair simple rule", [plan_once_then_fair_simple()], False),
        (f"one thought of {think} ticks at the start, then its list, then the fair simple rule",
         [plan_once_then_fair_simple(think_ticks=think)], False),
        (f"short rule, {slow}, stands", [charged(short_rule, think, "stand")], False),
        (f"search A, {slow}, stands, does NOT know it is slow", [charged(a(), think, "stand")], False),
        (f"search A, {slow}, keeps going, does NOT know it is slow", [charged(a(), think, "keep_going")], False),
        (f"search A, {slow}, stands, knows it is slow", [charged(a(think=think), think, "stand")], False),
        (f"search A, {slow}, keeps going, knows it is slow", [charged(a(think=think), think, "keep_going")], False),
        ("search with foresight", [search_player(seed=room_number, foresight=True)], True),
    ]


class Clocked:
    """A player with a stopwatch on it: the real seconds it took, and how many times it was asked."""

    def __init__(self, player) -> None:
        self.player, self.seconds, self.asked = player, 0.0, 0

    def __call__(self, obs: dict):
        began = time.perf_counter()
        command = self.player(obs)
        self.seconds, self.asked = self.seconds + time.perf_counter() - began, self.asked + 1
        return command


def report(rooms, think: int = 30, random_plays: int = 20, only: str = "", **settings) -> list:
    """One row per player: (name, mean score, caught, tipped, [score per room], milliseconds per question).
    `settings` go to make_room. only: play just the rows whose name holds this text."""
    rows: dict = {}
    for number in rooms:
        room = make_room(number, **settings)
        for name, plays, unfair in players(number, think, random_plays):
            name = name + " (UNFAIR, upper reference)" if unfair else name
            if only not in name:
                continue
            row = rows.setdefault(name, {"scores": [], "caught": 0, "tipped": 0, "seconds": 0.0, "asked": 0})
            games = []
            for player in plays:
                clocked = Clocked(player)
                games.append(play(room, clocked, unfair=unfair))
                row["seconds"], row["asked"] = row["seconds"] + clocked.seconds, row["asked"] + clocked.asked
            row["scores"].append(sum(g.score for g in games) / len(games))
            row["caught"] += sum(g.caught for g in games)
            row["tipped"] += sum(g.tipped for g in games)
    return [(name, sum(r["scores"]) / len(r["scores"]), r["caught"], r["tipped"], r["scores"],
             1000 * r["seconds"] / max(r["asked"], 1)) for name, r in rows.items()]


def switches(take_early: bool, auto_grab: bool, pair_overlap) -> str:
    """The first line of the report: which of the three switches are on."""
    pair = "off (None: today's rooms)" if pair_overlap is None else f"on at chance {pair_overlap}"
    return (f"Bench task. Switches: take_early {'ON (version 1)' if take_early else 'off (version 2)'}; "
            f"auto_grab {'on (today: fetch grabs by itself)' if auto_grab else 'OFF (the player must give the grab)'}; "
            f"pair_overlap {pair}.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=MOST_ROOMS, help="how many rooms (at most 3 without --allow-sweep)")
    ap.add_argument("--first", type=int, default=0, help="the first room number (0 to 2: smoke only; 100 to 149: to measure)")
    ap.add_argument("--take-early", action="store_true", help="version 1: a flask may be taken before it tips")
    ap.add_argument("--no-auto-grab", action="store_true", help="fetch on a flask only walks under it; the player must grab")
    ap.add_argument("--pair-overlap", type=float, default=None, help="chance that a neighbouring pair tips together (default: off)")
    ap.add_argument("--cut-walk", action="store_true", help="a walk ends at the next cell when a wobble starts (not in the simulator today)")
    ap.add_argument("--think", type=int, default=30, help="ticks one thought costs the charged players (10 ticks = 1 s)")
    ap.add_argument("--random-plays", type=int, default=20)
    ap.add_argument("--only", default="", help="play only the rows whose name holds this text")
    ap.add_argument("--allow-sweep", action="store_true", help="more than 3 rooms. Only with CR's yes.")
    args = ap.parse_args(argv)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms is a sweep. Sweeps need CR's yes (what, where, how long). "
              f"With her yes, add --allow-sweep. Without it, at most {MOST_ROOMS} rooms.")
        return 2
    rooms = range(args.first, args.first + args.rooms)
    print(switches(args.take_early, not args.no_auto_grab, args.pair_overlap))
    print(f"cut_walk {'on' if args.cut_walk else 'off'}. Rooms {rooms[0]} to {rooms[-1]}. A thought = {args.think} ticks.")
    print(LEGEND)
    if any(n <= 2 for n in rooms):
        print("NOTE: rooms 0 to 2 have been seen with over 30 settings. They are for smoke trials only, never a result.")
    if any(150 <= n <= 199 for n in rooms):
        print("WARNING: rooms 150 to 199 are kept back until CR says so (the coordinator's choice, to be confirmed by CR).")
    began = time.perf_counter()
    rows = report(rooms, args.think, args.random_plays, args.only, take_early=args.take_early, cut_walk=args.cut_walk,
                  auto_grab=not args.no_auto_grab, pair_overlap=args.pair_overlap)
    for name, mean, caught, tipped, scores, ms in rows:
        each = " ".join(f"{s:.2f}" for s in scores)
        print(f"{name:80s} mean score {mean:.3f}   caught {caught} of {tipped} tipped   rooms: {each}   {ms:.2f} ms a question")
    print(f"All of it took {time.perf_counter() - began:.1f} s. {len(rooms)} rooms is a smoke trial, not a result.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
