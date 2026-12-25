"""The falling object played in both worlds: one row per room, on the grid version or in the 3D room, and the check
that the two give the same score, ticks and commands room by room (Dec 18, 2026).

The players are the grid version's (bench_players.py, bench_search.py, bench_thinking.py); the 3D room takes them
unchanged (fastenough/tasks/bench/skills.py). Agents:
  random        random play, one play a room (stream "bench random <room> play <i>"; --random-plays for more, averaged)
  built_simple  the old reflex (for information)      fair_simple   the paper's fair simple rule
  short_rule    the paper's best short rule           planner_a     the planner, setting A (bench_report.SEARCH_A)
  planner_b     the planner, setting B                cheat_planner the cheat planner (told the hidden moments)
Which rule is THE reflex rule and which search THE planner is a choice not yet made (bench_report.py).
--charge N makes the player wait N ticks before every command (bench_thinking.charged, "stand"), one row per charge.

Run:  python -m fastenough.design.bench_3d --agent short_rule --first 0 --rooms 50 --out FILE.csv [--simulator]
      python -m fastenough.design.bench_3d --check --agents random short_rule planner_a --first 0 --rooms 3
      python -m fastenough.design.bench_3d --compare GRID.csv SIM.csv       (rows already written, room by room)
      python -m fastenough.design.bench_3d --lead PLANNER.csv REFLEX.csv    (mean lead, paired 95 % interval)
Rows: task,room,agent,charge,world,score,ticks,caught,tipped,commands,log,think_mean,think_max,seconds,sim_seconds,
steps_max,steps_total. `commands` is how many; `log` is the first 12 hex digits of the sha1 of the whole command list
(tick, command, tick), so two rows with the same log played the same commands at the same ticks. `steps_max` is the
most search steps one plan took in the room and `steps_total` the steps of all its plans (bench_search.Steps: one step
= one command played forward in a model room); 0 for a rule, which searches nothing. Rooms 150 to 199 are kept back
(refused).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import time
from pathlib import Path

from fastenough.design.bench_grid import make_room, play
from fastenough.design.bench_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.bench_report import SEARCH_A, SEARCH_B, Clocked
from fastenough.design.bench_search import search_player
from fastenough.design.bench_thinking import charged
from fastenough.names import player_name

AGENTS = ("random", "built_simple", "fair_simple", "short_rule", "planner_a", "planner_b", "cheat_planner")
COLUMNS = ["task", "room", "agent", "charge", "world", "score", "ticks", "caught", "tipped", "commands", "log", "think_mean",
           "think_max", "seconds", "sim_seconds", "steps_max", "steps_total"]
KEPT_BACK = range(150, 200)


def players(agent: str, room: int, random_plays: int = 1) -> tuple:
    """([a new player for each play of the room], unfair). Every search player is made new for every game."""
    if agent == "random":
        return [random_play(f"{room} play {i}") for i in range(random_plays)], False
    if agent == "planner_a":
        return [search_player(seed=room, **SEARCH_A)], False
    if agent == "planner_b":
        return [search_player(seed=room, **SEARCH_B)], False
    if agent == "cheat_planner":
        return [search_player(seed=room, foresight=True)], True
    return [{"built_simple": built_simple, "fair_simple": fair_simple, "short_rule": short_rule}[agent]], False


def digest(commands) -> str:
    return hashlib.sha1(repr([(a, tuple(c), b) for a, c, b in commands]).encode()).hexdigest()[:12]


def one(world, room: int, agent: str, charge: int = 0, random_plays: int = 1, **settings) -> dict:
    """One row: the room played by the agent in `world` (None: the grid version; else (env, skills): the 3D room)."""
    plays, unfair = players(agent, room, random_plays)
    began, games, thought, sim = time.perf_counter(), [], [], 0.0
    for player in plays:
        clocked = Clocked(charged(player, charge, "stand") if charge else player)
        if world is None:
            games.append(play(make_room(room, **settings), clocked, unfair=unfair))
        else:
            from fastenough.tasks.bench.skills import play as play3d  # pylint: disable=import-outside-toplevel
            env, skills = world
            games.append(play3d(env, skills, room, clocked, unfair=unfair))
            sim += skills.sim_seconds
        thought.append(clocked.seconds / max(clocked.asked, 1))
    g, n = games[0], len(games)
    ticks = g.commands[-1][2] if g.commands else 0
    counters = [p.steps for p in plays if hasattr(p, "steps")]  # the search players' step counters (bench_search.Steps)
    return {"task": "bench", "room": room, "agent": agent, "charge": charge, "world": "board" if world is None else "simulator",
            "score": round(sum(x.score for x in games) / n, 4), "ticks": ticks, "caught": sum(x.caught for x in games),
            "tipped": sum(x.tipped for x in games), "commands": len(g.commands), "log": digest(g.commands) if n == 1 else "",
            "think_mean": round(sum(thought) / n, 5), "think_max": round(max(thought), 5),
            "seconds": round(time.perf_counter() - began, 2), "sim_seconds": round(sim, 2),
            "steps_max": max([c.largest for c in counters] or [0]), "steps_total": sum(c.total for c in counters)}


def world_3d(**settings) -> tuple:
    """The 3D room and its skills, built once (about 3 s)."""
    from fastenough.tasks.bench.env3d import BenchLab3DEnv  # pylint: disable=import-outside-toplevel
    from fastenough.tasks.bench.skills import Skills  # pylint: disable=import-outside-toplevel
    env = BenchLab3DEnv(realistic_bg=False, settings=settings or None)
    env.reset(seed=0)
    return env, Skills(env)


SAME = ("score", "ticks", "commands", "log")


def check(rooms, agents, charge: int = 0, verbose: bool = True, **settings) -> list:
    """Play every room with every agent in both worlds; the rows that differ in score, ticks or commands, as
    (room, agent, grid row, 3D row). An empty list is the standard met on these rooms."""
    world, bad = world_3d(**settings), []
    for agent in agents:
        for room in rooms:
            a, b = one(None, room, agent, charge, **settings), one(world, room, agent, charge, **settings)
            same = all(a[k] == b[k] for k in SAME)
            if verbose:
                print(f"room {room:3d} {agent:13s} grid {a['score']:.4f} {a['ticks']:3d} ticks {a['commands']:3d} commands {a['log']}"
                      f"   3D {b['score']:.4f} {b['ticks']:3d} ticks {b['commands']:3d} commands {b['log']}   "
                      f"{'same' if same else 'DIFFERENT'}   ({b['seconds']} s)", flush=True)
            if not same:
                bad.append((room, agent, a, b))
    world[0].close()
    return bad


def rows_of(file) -> dict:
    """The rows of a csv by (room, charge), numbers as numbers."""
    with Path(file).open(newline="") as f:
        out = {}
        for r in csv.DictReader(f):
            whole = ("room", "charge", "ticks", "caught", "tipped", "commands", "steps_max", "steps_total")
            r.update({k: (int(r[k]) if k in whole else float(r[k])) for k in r if k not in ("task", "agent", "world", "log")})
            out[(r["room"], r["charge"])] = r
    return out


def compare(grid_file, sim_file) -> list:
    """The (room, charge) keys at which two files of rows differ in score, ticks or commands; rooms in one file only count."""
    a, b = rows_of(grid_file), rows_of(sim_file)
    return sorted(k for k in set(a) | set(b) if k not in a or k not in b or any(a[k][c] != b[k][c] for c in SAME))


def lead(planner_file, reflex_file, charge: int = 0) -> str:
    """Planner minus reflex rule, room by room: mean, paired 95 % interval (gate.paired_interval), ahead/behind/tied."""
    import numpy as np  # pylint: disable=import-outside-toplevel
    from fastenough.tasks.fire.gate import paired_interval  # pylint: disable=import-outside-toplevel
    a, b = rows_of(planner_file), rows_of(reflex_file)
    rooms = sorted(r for r, c in a if c == charge and (r, 0) in b)
    diff = np.array([a[(r, charge)]["score"] - b[(r, 0)]["score"] for r in rooms])
    lo, hi = paired_interval(diff)
    return (f"{len(rooms)} rooms: planner {np.mean([a[(r, charge)]['score'] for r in rooms]):.3f}, reflex rule "
            f"{np.mean([b[(r, 0)]['score'] for r in rooms]):.3f}, lead {diff.mean():+.3f} [{lo:+.3f}, {hi:+.3f}], "
            f"ahead {int((diff > 0).sum())} behind {int((diff < 0).sum())} tied {int((diff == 0).sum())}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--agent", type=player_name, default="short_rule", choices=AGENTS)
    ap.add_argument("--agents", nargs="+", type=player_name, default=["random", "short_rule", "planner_a"], choices=AGENTS, help="for --check")
    ap.add_argument("--charge", type=int, nargs="+", default=[0], help="ticks the player waits before every command; several: one row each")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--random-plays", type=int, default=1)
    ap.add_argument("--out", help="the csv to write (one row per room per charge)")
    ap.add_argument("--simulator", action="store_true", help="play in the 3D room, not on the grid version")
    ap.add_argument("--check", action="store_true", help="play both worlds and compare, no csv")
    ap.add_argument("--compare", nargs=2, metavar="CSV", help="two files of rows: the rooms that differ")
    ap.add_argument("--lead", nargs=2, metavar="CSV", help="planner rows, reflex rule rows: the lead with its interval")
    args = ap.parse_args(argv)
    if args.compare:
        bad = compare(*args.compare)
        print(f"{len(bad)} rows differ" + (f": {bad}" if bad else ""))
        return 1 if bad else 0
    if args.lead:
        print(lead(*args.lead, charge=args.charge[0]))
        return 0
    rooms = range(args.first, args.first + args.rooms)
    if any(n in KEPT_BACK for n in rooms):
        print("Refused: rooms 150 to 199 are kept back and must not be played until the owner says so.")
        return 2
    if args.check:
        bad = check(rooms, args.agents, args.charge[0])
        print(f"{len(bad)} of {len(rooms) * len(args.agents)} rows differ between the grid version and the 3D room.")
        return 1 if bad else 0
    if not args.out:
        ap.error("--out is needed without --check")
    world = world_3d() if args.simulator else None
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for room in rooms:
            for charge in args.charge:
                row = one(world, room, args.agent, charge, args.random_plays)
                writer.writerow(row)
                f.flush()
                print(row, flush=True)
    if world is not None:
        world[0].close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
