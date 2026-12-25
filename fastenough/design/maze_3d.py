"""The maze's players on the grid version and in the 3D room, one row per room and player, and the check that the two
worlds agree room by room (score, ticks, caught, every command).

Run from the repo root with the project's Python (the simulator only on della-vis1):
    python -m fastenough.design.maze_3d --rooms 3 --out fastenough/design/results/maze_3d/maze_board_rooms_0.csv
    python -m fastenough.design.maze_3d --rooms 3 --simulator --out fastenough/design/results/maze_3d/maze_sim_rooms_0.csv
    python -m fastenough.design.maze_3d --compare board.csv sim.csv
The players (--players, all by default): random (maze_players.random_play(room number)), reflex (THE reflex rule,
maze_players.fair_simple), planner (the search program, maze_search.search_player at width 40, told no future),
fast_cart (maze_fast_cart.fast_cart_rule) and cheat_planner (the search program told the calls to come:
maze_report.foresight).
A player sees the same observation in both worlds (fastenough/tasks/maze/skills.py gives maze_grid.observe key for
key), so the same player gives the same commands, and the rows are held equal column by column by `compare`.
Rooms 150 to 199 are kept back (maze_rooms.make_room) and refused without --allow-kept-back.
"""

from __future__ import annotations

import argparse
import csv
import time
from functools import partial
from pathlib import Path

from fastenough.design.maze_fast_cart import fast_cart_rule
from fastenough.design.maze_grid import play
from fastenough.design.maze_players import fair_simple, random_play
from fastenough.design.maze_report import foresight, searching
from fastenough.design.maze_rooms import LAYOUTS, NAMES, make_room
from fastenough.design.maze_search import STEPS, WIDTH
from fastenough.names import player_name

KEPT_BACK = range(150, 200)
COLUMNS = ["task", "room", "layout", "player", "world", "score", "points", "total", "caught", "ticks", "commands", "wait",
           "plans", "steps_max", "steps_total", "seconds", "sim_seconds", "command_list"]
# wait: ticks the planner stands before every plan (0: not made to wait). plans, steps_max, steps_total: the plans the
# search made in the run, the search steps of its largest single plan and of all its plans (maze_search.Steps; 0 for a
# player that does not search).
HELD = ("score", "ticks", "caught", "commands", "command_list")  # the columns the two worlds must agree on
PLAYERS = {
    "random": lambda room, number, width: random_play(number),
    "reflex": lambda room, number, width: fair_simple,
    "planner": lambda room, number, width: searching(width),
    "fast_cart": lambda room, number, width: fast_cart_rule,
    "cheat_planner": lambda room, number, width: foresight(room, width),
}


def settings_of(args) -> dict:
    """The room's settings from the command line, as make_room and MazeConfig take them."""
    return {"follower_ticks": args.follower_ticks, "called": args.called, "bag": args.bag, "follower": not args.no_follower,
            "settings": {"tie": args.tie, "first": args.first_mover, "contact": args.contact}}


def room_of(number: int, how: dict):
    return make_room(number, None, how["bag"], how["called"], how["follower_ticks"], 1, how["follower"], **how["settings"])


def open_simulator(how: dict):
    """The 3D room with these settings, and its skills (fastenough/tasks/maze/env.py, skills.py)."""
    from fastenough.tasks.maze.env import MazeConfig, MazeLab3DEnv  # pylint: disable=import-outside-toplevel
    from fastenough.tasks.maze.skills import Skills  # pylint: disable=import-outside-toplevel

    config = MazeConfig(how["follower_ticks"], how["called"], how["bag"], how["follower"], tuple(sorted(how["settings"].items())))
    env = MazeLab3DEnv(maze_config=config, realistic_bg=False)
    env.reset(seed=0)
    return env, Skills(env)


def one_run(number: int, name: str, how: dict, width: int = WIDTH, skills=None) -> dict:
    """One row: `name` plays room `number` on the grid version, or in the 3D room when `skills` is given."""
    room, began, commands = room_of(number, how), time.perf_counter(), []
    STEPS.reset()
    if skills is None:
        player, log = PLAYERS[name](room, number, width), []
        end = play(room, player, log)
        commands, t, caught, home, sim = [command for _, command, _ in log], end.t, end.caught, end.home, 0.0
    else:
        skills.env.reset(seed=number)
        skills.start()
        player = PLAYERS[name](skills.room, number, width)
        while not skills.over:
            command = player(skills.observe())
            skills.do(command)
            commands.append(command)
        game = skills.game
        t, caught, home, sim = game.t, game.caught, game.home, skills.sim_seconds
    points, total = sum(room.items[k][1] for k in home), sum(item[1] for item in room.items.values())
    return {"task": "maze", "room": number, "layout": NAMES[number % len(NAMES)], "player": name,
            "world": "board" if skills is None else "simulator", "score": round(points / total, 4), "points": points,
            "total": total, "caught": int(caught), "ticks": t, "commands": len(commands), "wait": 0, **STEPS.row(),
            "seconds": round(time.perf_counter() - began, 2), "sim_seconds": round(sim, 2),
            "command_list": " ".join(f"{kind}:{arg}".replace(" ", "") for kind, arg in commands)}


def compare(board: list, sim: list) -> tuple:
    """(rows held equal, rows that differ as [(room, player, column, board value, simulator value)]). Rows are
    matched by room and player; a row with no partner is a difference too."""
    key = lambda row: (int(row["room"]), row["player"])
    first, second = {key(r): r for r in board}, {key(r): r for r in sim}
    equal, differ = 0, []
    for k in sorted(set(first) | set(second)):
        if k not in first or k not in second:
            differ.append((*k, "missing", k in first, k in second))
            continue
        bad = [(col, first[k][col], second[k][col]) for col in HELD if str(first[k][col]) != str(second[k][col])]
        differ.extend((*k, *b) for b in bad)
        equal += not bad
    return equal, differ


def read(path) -> list:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=3)
    ap.add_argument("--players", nargs="+", type=player_name, default=list(PLAYERS), choices=list(PLAYERS))
    ap.add_argument("--simulator", action="store_true", help="play in the 3D room, not on the grid version")
    ap.add_argument("--follower-ticks", type=int, default=6, help="the cart's ticks for one square (5 in the stored result with the largest lead)")
    ap.add_argument("--tie", default="random")
    ap.add_argument("--first-mover", default="follower", choices=("follower", "robot"))
    ap.add_argument("--contact", default="ends", choices=("ends", "blocks"))
    ap.add_argument("--called", type=int, default=4)
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--no-follower", action="store_true")
    ap.add_argument("--width", type=int, default=WIDTH)
    ap.add_argument("--out", metavar="FILE.csv")
    ap.add_argument("--compare", nargs=2, metavar=("BOARD.csv", "SIM.csv"), help="hold two row files to each other and stop")
    ap.add_argument("--allow-kept-back", action="store_true", help="only after the owner has said rooms 150 to 199 may be played")
    args = ap.parse_args(argv)
    if args.compare:
        equal, differ = compare(read(args.compare[0]), read(args.compare[1]))
        for line in differ:
            print("differs:", *line)
        print(f"{equal} row(s) equal on {', '.join(HELD)}; {len(differ)} difference(s).")
        return 0 if not differ else 1
    numbers = range(args.first, args.first + args.rooms)
    if any(n in KEPT_BACK for n in numbers) and not args.allow_kept_back:
        print("Refused: rooms 150 to 199 are kept back and must not be played until the owner says so.")
        return 2
    how, skills = settings_of(args), None
    if args.simulator:
        env, skills = open_simulator(how)
    out = Path(args.out) if args.out else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
    handle = out.open("w", newline="", encoding="utf-8") if out else None
    writer = csv.DictWriter(handle, fieldnames=COLUMNS) if handle else None
    if writer:
        writer.writeheader()
    print(f"The follower in the maze, {'3D room' if args.simulator else 'grid version'}. Rooms {numbers[0]} to {numbers[-1]}, "
          f"cart {args.follower_ticks} ticks a square, ties {args.tie}, players {', '.join(args.players)}.", flush=True)
    for number in numbers:
        for name in args.players:
            row = one_run(number, name, how, args.width, skills)
            print(row, flush=True)
            if writer:
                writer.writerow(row)
                handle.flush()
    if handle:
        handle.close()
        print(f"Wrote {len(numbers) * len(args.players)} rows to {out}.")
    if skills is not None:
        env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
