"""A small report on the bench task (idea 6): every player on a few rooms, in plain lines. No simulator, no model.

Run:  python -m fastenough.design.bench_report --rooms 3                (version 2: flasks are caught as they tip)
      python -m fastenough.design.bench_report --rooms 3 --take-early   (version 1: the doc as worded)

It plays at most 3 rooms. More is a sweep, and sweeps need CR's yes: only then add --allow-sweep.

For each player it prints the mean score over the rooms, how many flasks it caught while they wobbled of how many
wobbled on the bench, the score in each room, and the real time the player took per question in milliseconds
(measured on this machine; the "thought" some players are charged is a number of ticks of the run, not this time).
"""

from __future__ import annotations

import argparse
import time

from fastenough.design.bench_grid import make_room, play
from fastenough.design.bench_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.bench_search import charged, plan_once_then_fair_simple, search_player

MOST_ROOMS = 3


def players(room_number: int, think: int, random_plays: int) -> list:
    """(name, [a new player for each play of this room]). Every search player is made new for every game."""
    search = lambda **more: search_player(seed=room_number, **more)
    return [
        (f"random play ({random_plays} plays a room)", [random_play(f"{room_number} play {i}") for i in range(random_plays)]),
        ("built simple rule", [built_simple]),
        ("fair simple rule", [fair_simple]),
        ("short rule", [short_rule]),
        ("search, again at every question", [search()]),
        ("search, again every 2 s while standing", [search(rethink=20)]),
        ("plan once, then the fair simple rule", [plan_once_then_fair_simple()]),
        (f"short rule, {think} ticks a thought, stands", [charged(short_rule, think, "stand")]),
        (f"search, {think} ticks a thought, stands", [charged(search(), think, "stand")]),
        (f"search, {think} ticks a thought, keeps going", [charged(search(), think, "keep_going")]),
        ("search with foresight (UNFAIR, upper reference)", [search(foresight=True)]),
    ]


class Clocked:
    """A player with a stopwatch on it: the real seconds it took, and how many times it was asked."""

    def __init__(self, player) -> None:
        self.player, self.seconds, self.asked = player, 0.0, 0
        self.foresight = bool(getattr(player, "foresight", False))

    def __call__(self, obs: dict):
        began = time.perf_counter()
        command = self.player(obs)
        self.seconds, self.asked = self.seconds + time.perf_counter() - began, self.asked + 1
        return command


def report(rooms, think: int = 30, random_plays: int = 20, **settings) -> list:
    """One row per player: (name, mean score, caught, tipped, [score per room], milliseconds per question)."""
    rows: dict = {}
    for number in rooms:
        room = make_room(number, **settings)
        for name, plays in players(number, think, random_plays):
            row = rows.setdefault(name, {"scores": [], "caught": 0, "tipped": 0, "seconds": 0.0, "asked": 0})
            games = []
            for player in plays:
                clocked = Clocked(player)
                games.append(play(room, clocked))
                row["seconds"], row["asked"] = row["seconds"] + clocked.seconds, row["asked"] + clocked.asked
            row["scores"].append(sum(g.score for g in games) / len(games))
            row["caught"] += sum(g.caught for g in games)
            row["tipped"] += sum(g.tipped for g in games)
    return [(name, sum(r["scores"]) / len(r["scores"]), r["caught"], r["tipped"], r["scores"],
             1000 * r["seconds"] / max(r["asked"], 1)) for name, r in rows.items()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=MOST_ROOMS, help="how many rooms (at most 3 without --allow-sweep)")
    ap.add_argument("--first", type=int, default=0, help="the first room number")
    ap.add_argument("--take-early", action="store_true", help="version 1: a flask may be taken before it tips")
    ap.add_argument("--cut-walk", action="store_true", help="a walk ends at the next cell when a wobble starts (not in the simulator today)")
    ap.add_argument("--think", type=int, default=30, help="ticks one thought costs the charged players (10 ticks = 1 s)")
    ap.add_argument("--random-plays", type=int, default=20)
    ap.add_argument("--allow-sweep", action="store_true", help="more than 3 rooms. Only with CR's yes.")
    args = ap.parse_args(argv)
    if args.rooms > MOST_ROOMS and not args.allow_sweep:
        print(f"Refused: {args.rooms} rooms is a sweep. Sweeps need CR's yes (what, where, how long). "
              f"With her yes, add --allow-sweep. Without it, at most {MOST_ROOMS} rooms.")
        return 2
    rooms = range(args.first, args.first + args.rooms)
    began = time.perf_counter()
    rows = report(rooms, args.think, args.random_plays, take_early=args.take_early, cut_walk=args.cut_walk)
    print(f"Bench task, version {1 if args.take_early else 2} (take_early {'on' if args.take_early else 'off'}), "
          f"cut_walk {'on' if args.cut_walk else 'off'}, rooms {rooms[0]} to {rooms[-1]}, a thought = {args.think} ticks.")
    for name, mean, caught, tipped, scores, ms in rows:
        each = " ".join(f"{s:.2f}" for s in scores)
        print(f"{name:48s} mean score {mean:.3f}   caught {caught} of {tipped} tipped   rooms: {each}   {ms:.2f} ms a question")
    print(f"All of it took {time.perf_counter() - began:.1f} s. {len(rooms)} rooms is a smoke trial, not a result.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
