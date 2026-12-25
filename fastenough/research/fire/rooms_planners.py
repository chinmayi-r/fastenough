"""The rooms planner played one command at a time (fastenough/design/rooms_planner.py; DESIGN.md, chunk 19).

For the alarm, glass, wind, flood and people tasks, fire, and the composed tasks burst (a flood the robot is not told
about until the pipe bursts), lockdown (an alarm it is not told about until it sounds, in half the rooms) and combo
(alarm, glass and people at once), and the extinguisher (its sprays are in the search: rooms_planner.sprayed). At every
decision the room is written as tables, the
best plan on them is found, and its first command is done. Then it is all done again, as the fire planner was played
(fastenough.tasks.fire.planner) and the timed one (timed_planners.py).

  planner         the tables are a forecast from what an agent is shown
  cheat_planner   the reference: the tables are the room's own future
  --charge N      every decision costs N ticks, and the robot stands while it thinks. The planner knows the cost: it
                  plans from the state the robot will be in when the thought ends (gate.thinker).

By default the room is the grid version (fastenough.design.rooms_grid.Room). --simulator plays the same in kinder.
Log rows: (command, None, tick, result, seconds thought, search steps).

Run: python -m fastenough.research.fire.rooms_planners --task alarm --agent planner --rooms 50 --out alarm_planner.csv
"""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

from fastenough.design import rooms_planner as rp
from fastenough.names import player_name
from fastenough.design.rooms_grid import Room
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.skills import Skills

TASKS = ("fire", "alarm", "glass", "wind", "flood", "people", "burst", "lockdown", "combo", "extinguisher")
COLUMNS = ["task", "room", "agent", "charge", "world", "score", "ticks", "health", "commands", "think_mean", "think_max",
           "steps_max", "capped", "seconds"]


def run(skills: Skills, tables: tuple | None = None, charge: int = 0, caution: float = 1.0, alarm: str = "middle",
        limit: int = 200_000) -> list:
    """Play from now until the planner has nothing left to do. tables: the room's own future (cheat_planner)."""
    session, log = Session(skills), []
    while not skills.over:
        began = time.perf_counter()
        seen = rp.seen_true(skills, rp.true_now(skills, tables), caution) if tables is not None else rp.seen_now(skills, caution, alarm)
        state = rp.state_of(skills)
        start = rp.stand(seen, state, charge) if charge else state
        _, commands, steps = rp.plan(seen, start, limit)
        thought = time.perf_counter() - began
        if charge:
            skills.wait(charge)  # the robot stands while the plan is made
            if skills.over:
                break
        if not commands and not skills.carrying():
            break  # nothing on the tables is worth going for
        command = commands[0] if commands else ("home", True)  # a load and no plan that banks it: try anyway
        before = skills.ticks
        result = follow(session, seen, start, command) if commands else session.do(command)
        log.append((command, None, skills.ticks, result, thought, steps))
        if not commands and not result.done:
            break
        if skills.ticks == before:
            skills.wait(1)  # a command that changed nothing still costs a tick
    return log


def follow(session: Session, seen, start, command: tuple):
    """One command of a plan, walked the plan's own way: one cell at a time with the command "go", then the pick, the
    drop or the sweep. Until Dec 18 the command itself was sent ("get item 5"), and the walk skill chose its own way
    among equally short ones from the water and fire it saw at that moment. The plan had counted another way, and in a
    flood room that could cost 10 ticks. Stops at the first step the room does not carry out; the planner then plans
    again."""
    path = rp.path_of(seen, start, command)
    if path is None:
        return session.do(command)
    flags = tuple(x for x in command[1:] if x is True or x == "glass")  # `is`: item 1 == True
    for cell in path:
        result = session.do(("go", cell) + flags)
        if not result.done:
            return result
    name = command[0]
    return session.do(("pick", command[1]) if name == "get" else ("drop",) if name == "home" else ("take",) if name == "take"
                      else ("spray", command[1]) if name == "spray" else ("sweep", command[1]))


def play(env, skills: Skills, task: str, room: int, agent: str, charge: int = 0, spare: Room | None = None, **how) -> dict:
    env.reset(seed=room)
    skills.start()
    tables = None
    if agent in ("cheat_planner", "planner_known"):
        spare.reset(seed=room)
        tables = rp.true_tables(spare)
    began = time.perf_counter()
    log = run(skills, tables, charge, **how)
    thought, steps = [e[4] for e in log] or [0.0], [e[5] for e in log] or [0]
    return {"task": task, "room": room, "agent": agent, "charge": charge, "score": round(skills.score(), 4),
            "ticks": skills.ticks, "health": skills.info.get("health", 100.0), "commands": len(log),
            "think_mean": round(sum(thought) / len(thought), 4), "think_max": round(max(thought), 4),
            "steps_max": max(steps), "capped": sum(s >= how.get("limit", 200_000) for s in steps),
            "seconds": round(time.perf_counter() - began, 2)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="fire", choices=TASKS)
    ap.add_argument("--agent", type=player_name, default="planner", choices=["planner", "cheat_planner"])
    ap.add_argument("--charge", type=int, nargs="+", default=[0], help="ticks every decision costs; several: one run each")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--out", required=True)
    ap.add_argument("--simulator", action="store_true", help="play in kinder, not on the grid version")
    ap.add_argument("--caution", type=float, default=1.0, help="how much faster than average the forecast fire spreads")
    ap.add_argument("--alarm", default="middle", choices=["middle", "early", "late"], help="where an alarm that has not sounded is assumed to fall")
    ap.add_argument("--limit", type=int, default=200_000, help="search steps a plan may take")
    args = ap.parse_args(argv)
    if args.simulator:
        from fastenough.tasks.fire.env import FireLab3DEnv  # pylint: disable=import-outside-toplevel
        env = FireLab3DEnv(level=2, task=args.task, realistic_bg=False)
    else:
        env = Room(args.task)
    env.reset(seed=args.first)
    skills, spare = Skills(env), Room(args.task)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for room in range(args.first, args.first + args.rooms):
            for charge in args.charge:
                row = play(env, skills, args.task, room, args.agent, charge, spare, caution=args.caution, alarm=args.alarm,
                           limit=args.limit)
                row["world"] = "simulator" if args.simulator else "board"
                writer.writerow(row)
                f.flush()
                print(row, flush=True)
    env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
