"""The hidden room's players on the grid version and in the 3D room, one row per room and player, and the check that
the two worlds agree room by room (score, ticks, caught, every command). As maze_3d.py, for the hidden room.

Run from the repo root with the project's Python (the simulator only on della-vis1):
    python -m fastenough.design.cupboard_3d --rooms 3 --out fastenough/design/results/maze_3d/cupboard_board_rooms_0.csv
    python -m fastenough.design.cupboard_3d --rooms 3 --simulator --out fastenough/design/results/maze_3d/cupboard_sim_rooms_0.csv
    python -m fastenough.design.cupboard_3d --compare board.csv sim.csv
The players (--players, all by default): random (cupboard_players.random_play(room number)), reflex (THE reflex rule,
cupboard_players.fair_simple), short (the paper's best short rule), planner (cupboard_search.search_player, told
nothing), cheat_planner (the same told what every cupboard holds).
--wait N [N ...] (Dec 18): the planner MADE TO WAIT, one row per room per N beside the other players' rows: the robot
stands N ticks (the command ("wait", N) through the grid rules, as the fire room's --charge does) before every plan,
cupboard_thinking.charged(plan, N, "stand", per="plan"): a plan is made at the start, after every opening, and when the
line is used up or its next command fails its check; the planner is shown the room as it is when the thought ends.
N = 0 is the plain planner (search_player). The reflex rule and the other players are not made to wait.
ROOMS 100 TO 149 ARE THE MEASURED ROOMS OF THIS TASK AND HAVE NEVER BEEN PLAYED; 150 to 199 are kept back. Both are
refused here without --allow-kept-back, which needs the owner's word.
"""

from __future__ import annotations

import argparse
import csv
import time
from functools import partial
from pathlib import Path

from fastenough.design.cupboard_grid import play, unfair_truth
from fastenough.design.cupboard_players import fair_simple, random_play, short_rule
from fastenough.design.cupboard_rooms import make_room
from fastenough.design.cupboard_search import FILLINGS, STEPS, WIDTH, plan, search_player
from fastenough.design.cupboard_thinking import charged
from fastenough.design.maze_3d import COLUMNS, compare, read
from fastenough.design.maze_rooms import NAMES
from fastenough.names import player_name

KEPT_BACK = range(100, 200)
PLAYERS = {
    "random": lambda room, number, width: random_play(number),
    "reflex": lambda room, number, width: fair_simple,
    "short": lambda room, number, width: short_rule,
    "planner": lambda room, number, width: search_player(width, FILLINGS),
    "cheat_planner": lambda room, number, width: search_player(width, FILLINGS, unfair_truth(room)),
}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=3)
    ap.add_argument("--players", nargs="+", type=player_name, default=list(PLAYERS), choices=list(PLAYERS))
    ap.add_argument("--simulator", action="store_true", help="play in the 3D room, not on the grid version")
    ap.add_argument("--clock", default="cart", choices=("cart", "short_run"))
    ap.add_argument("--follower-ticks", type=int, default=5, help="the cart's ticks for one square (this task's default is 5)")
    ap.add_argument("--tie", default="random")
    ap.add_argument("--first-mover", default="follower", choices=("follower", "robot"))
    ap.add_argument("--contact", default="ends", choices=("ends", "blocks"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--width", type=int, default=WIDTH)
    ap.add_argument("--wait", type=int, nargs="+", default=[], metavar="N",
                    help="the planner made to wait: it stands N ticks before every plan; several: one row per room per N")
    ap.add_argument("--out", metavar="FILE.csv")
    ap.add_argument("--compare", nargs=2, metavar=("BOARD.csv", "SIM.csv"), help="hold two row files to each other and stop")
    ap.add_argument("--allow-kept-back", action="store_true", help="only after the owner has said rooms 100 to 199 may be played")
    return ap


def settings_of(args) -> dict:
    return {"clock": args.clock, "follower_ticks": args.follower_ticks, "bag": args.bag,
            "settings": {"tie": args.tie, "first": args.first_mover, "contact": args.contact}}


def room_of(number: int, how: dict):
    return make_room(number, how["clock"], None, how["bag"], how["follower_ticks"], **how["settings"])


def open_simulator(how: dict):
    from fastenough.tasks.maze.cupboard import CupboardConfig, CupboardLab3DEnv, CupboardSkills  # pylint: disable=import-outside-toplevel

    config = CupboardConfig(how["clock"], how["follower_ticks"], how["bag"], settings=tuple(sorted(how["settings"].items())))
    env = CupboardLab3DEnv(cupboard_config=config, realistic_bg=False)
    env.reset(seed=0)
    return env, CupboardSkills(env)


def made_to_wait(wait: int, width: int = WIDTH):
    """The planner made to wait `wait` ticks before every plan (cupboard_thinking.charged, mode "stand", per "plan")."""
    return charged(partial(plan, width=width, fillings=FILLINGS), wait, "stand", "plan")


def player_of(name: str, room, number: int, width: int, wait: int = 0):
    if wait and name != "planner":
        raise ValueError("only the planner is made to wait")
    return made_to_wait(wait, width) if wait else PLAYERS[name](room, number, width)


def one_run(number: int, name: str, how: dict, width: int = WIDTH, skills=None, wait: int = 0) -> dict:
    """One row: `name` plays room `number` on the grid version, or in the 3D room when `skills` is given.
    wait: the planner stands this many ticks before every plan (0: not made to wait)."""
    room, began, commands = room_of(number, how), time.perf_counter(), []
    STEPS.reset()
    if skills is None:
        player, log = player_of(name, room, number, width, wait), []
        end = play(room, player, log)
        commands, t, caught, home, sim = [command for _, command, _ in log], end.t, end.caught, end.home, 0.0
    else:
        skills.env.reset(seed=number)
        skills.start()
        player = player_of(name, skills.game.cupboard, number, width, wait)
        while not skills.over:
            command = player(skills.observe())
            skills.do(command)
            commands.append(command)
        game = skills.game
        t, caught, home, sim = game.t, game.caught, game.home, skills.sim_seconds
    points = sum(room.cupboards[k][1] for k in home)
    total = sum(value for k, (_, value, _) in room.cupboards.items() if room.full[k])
    return {"task": "cupboard", "room": number, "layout": NAMES[number % len(NAMES)], "player": name,
            "world": "board" if skills is None else "simulator", "score": round(points / total, 4), "points": points,
            "total": total, "caught": int(caught), "ticks": t, "commands": len(commands), "wait": wait, **STEPS.row(),
            "seconds": round(time.perf_counter() - began, 2), "sim_seconds": round(sim, 2),
            "command_list": " ".join(f"{kind}:{arg}".replace(" ", "") for kind, arg in commands)}


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if args.compare:
        equal, differ = compare(read(args.compare[0]), read(args.compare[1]))
        for line in differ:
            print("differs:", *line)
        print(f"{equal} row(s) equal; {len(differ)} difference(s).")
        return 0 if not differ else 1
    numbers = range(args.first, args.first + args.rooms)
    if any(n in KEPT_BACK for n in numbers) and not args.allow_kept_back:
        print("Refused: rooms 100 to 149 are the measured rooms and have never been played; 150 to 199 are kept back. The owner's word is needed.")
        return 2
    how, skills, env = settings_of(args), None, None
    if args.simulator:
        env, skills = open_simulator(how)
    out = Path(args.out) if args.out else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
    handle = out.open("w", newline="", encoding="utf-8") if out else None
    writer = csv.DictWriter(handle, fieldnames=COLUMNS) if handle else None
    if writer:
        writer.writeheader()
    print(f"The hidden room, {'3D room' if args.simulator else 'grid version'}. Rooms {numbers[0]} to {numbers[-1]}, clock {args.clock}, "
          f"cart {args.follower_ticks} ticks a square, ties {args.tie}, players {', '.join(args.players)}."
          + (f" The planner made to wait {', '.join(map(str, args.wait))} ticks before every plan." if args.wait else ""), flush=True)
    written = 0
    for number in numbers:
        for name in args.players:
            for wait in (args.wait if name == "planner" and args.wait else [0]):
                row = one_run(number, name, how, args.width, skills, wait)
                print(row, flush=True)
                written += 1
                if writer:
                    writer.writerow(row)
                    handle.flush()
    if handle:
        handle.close()
        print(f"Wrote {written} rows to {out}.")
    if env is not None:
        env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
