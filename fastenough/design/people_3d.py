"""People walking's players on the grid version and in the 3D room, one row per room and player, and the check that
the two worlds agree room by room (score, ticks, every command). As maze_3d.py, for people walking.

Run from the repo root with the project's Python (the simulator only on della-vis1):
    python -m fastenough.design.people_3d --rooms 3 --out fastenough/design/results/maze_3d/people_board_rooms_0.csv
    python -m fastenough.design.people_3d --rooms 3 --simulator --out fastenough/design/results/maze_3d/people_sim_rooms_0.csv
    python -m fastenough.design.people_3d --compare board.csv sim.csv
The players (--players, all by default): random (people_players.random_play(room number)), reflex (THE reflex rule,
people_players.fair_simple), short (the paper's best short rule), planner (people_search.search_player under the
room number as its seed, 4 guessed futures, width 40), cheat (the same told every pick length).
ROOMS 100 TO 149 ARE THE MEASURED ROOMS OF THIS TASK AND HAVE NEVER BEEN PLAYED; 150 to 199 are kept back. Both are
refused here without --allow-kept-back, which needs CR's word.
"""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

from fastenough.design.maze_3d import COLUMNS, compare, read
from fastenough.design.maze_rooms import NAMES
from fastenough.design.people_grid import points
from fastenough.design.people_players import fair_simple, random_play, short_rule
from fastenough.design.people_rooms import make_room
from fastenough.design.people_search import FUTURES, WIDTH, search_player
from fastenough.design.people_view import play, unfair_people

KEPT_BACK = range(100, 200)
PLAYERS = {
    "random": lambda room, number, width: random_play(number),
    "reflex": lambda room, number, width: fair_simple,
    "short": lambda room, number, width: short_rule,
    "planner": lambda room, number, width: search_player(number, width, FUTURES),
    "cheat": lambda room, number, width: search_player(number, width, FUTURES, foresight=True, truth=unfair_people(room)),
}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=3)
    ap.add_argument("--players", nargs="+", default=list(PLAYERS), choices=list(PLAYERS))
    ap.add_argument("--simulator", action="store_true", help="play in the 3D room, not on the grid version")
    ap.add_argument("--people", type=int, default=6, help="how many people come in during a run (2, 4, 6 or 8; 0: nobody)")
    ap.add_argument("--roster-hidden", action="store_true", help="each person is shown only from the tick they come in")
    ap.add_argument("--contact-cost", type=int, default=2)
    ap.add_argument("--tie-in-time", default="contact", choices=("contact", "clear"))
    ap.add_argument("--first-mover", default="people", choices=("people", "robot"))
    ap.add_argument("--bag", type=int, default=3)
    ap.add_argument("--width", type=int, default=WIDTH)
    ap.add_argument("--out", metavar="FILE.csv")
    ap.add_argument("--compare", nargs=2, metavar=("BOARD.csv", "SIM.csv"), help="hold two row files to each other and stop")
    ap.add_argument("--allow-kept-back", action="store_true", help="only after CR has said rooms 100 to 199 may be played")
    return ap


def settings_of(args) -> dict:
    return {"people": args.people, "bag": args.bag, "settings": {"roster_shown": not args.roster_hidden, "contact_cost": args.contact_cost,
                                                                  "tie_in_time": args.tie_in_time, "first": args.first_mover}}


def room_of(number: int, how: dict):
    return make_room(number, None, how["people"], how["bag"], **how["settings"])


def open_simulator(how: dict):
    from fastenough.tasks.maze.people import PeopleConfig, PeopleLab3DEnv, PeopleSkills  # pylint: disable=import-outside-toplevel

    env = PeopleLab3DEnv(people_config=PeopleConfig(how["people"], how["bag"], tuple(sorted(how["settings"].items()))), realistic_bg=False)
    env.reset(seed=0)
    return env, PeopleSkills(env)


def one_run(number: int, name: str, how: dict, width: int = WIDTH, skills=None) -> dict:
    """One row: `name` plays room `number` on the grid version, or in the 3D room when `skills` is given."""
    room, began, commands = room_of(number, how), time.perf_counter(), []
    if skills is None:
        player, log = PLAYERS[name](room, number, width), []
        end = play(room, player, log)
        commands, t, score, contacts, sim = [command for _, command, _ in log], end.t, points(end), end.contacts, 0.0
    else:
        skills.env.reset(seed=number)
        skills.start()
        player = PLAYERS[name](skills.game.people_room, number, width)
        while not skills.over:
            command = player(skills.observe())
            skills.do(command)
            commands.append(command)
        game = skills.game
        t, score, contacts, sim = game.t, game.points(), game.contacts, skills.sim_seconds
    total = sum(item[1] for item in room.items.values())
    return {"task": "people_walking", "room": number, "layout": NAMES[number % len(NAMES)], "player": name,
            "world": "board" if skills is None else "simulator", "score": round(score / total, 4), "points": score,
            "total": total, "caught": contacts, "ticks": t, "commands": len(commands),  # "caught" holds the contacts here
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
        print("Refused: rooms 100 to 149 are the measured rooms and have never been played; 150 to 199 are kept back. CR's word is needed.")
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
    print(f"People walking, {'3D room' if args.simulator else 'grid version'}. Rooms {numbers[0]} to {numbers[-1]}, {args.people} people, "
          f"players {', '.join(args.players)}. The column caught holds the contacts.", flush=True)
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
    if env is not None:
        env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
