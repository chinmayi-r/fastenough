"""Play rooms of any task (fire, alarm, glass, wind, flood, people, extinguisher) with the agents that need no model,
clock off (fastenough/research/fire/TASKS.md).

firelab/run_rooms.py also replays every room on the rule check's board, which knows only the fire task, and its
planners forecast only the fire; so for the new tasks this smaller runner is used. Agents:
  random        fastenough.tasks.fire.agents.random_agent, unchanged
  reflex        fastenough.tasks.fire.agents.reflex, unchanged: it ignores the alarm and walks around glass (never sweeps or steps on it)
  reflex_alarm  the reflex, plus one rule: once the alarm is on, fetch nothing from beyond the doorway and, with
                anything in the bag, go home first. The simplest fast answer to the alarm.
  reflex_step   the reflex, but where no route avoids the glass it walks over it (fewest pieces)
  reflex_sweep  the reflex, but where no route avoids the glass it first sweeps the pieces on the route of fewest pieces
  reflex_wind   the reflex, but an item the fire is blowing towards counts double (wind task)
  reflex_wet    the reflex, but an item in water or next to it counts double (flood task)
  reflex_items_first  the reflex, but people only once no item is left (people task; the reflex goes for a person first,
                since a person is worth more than any item)
  reflex_spray  the reflex, but an item that is burning or cut off by fire is sprayed first while charges last
                (extinguisher task; it fetches the extinguisher the first time)
  reflex_guard  takes the extinguisher first; then, before each fetch, sprays the fire that is within 2 cells of the
                most valuable item still on the floor (extinguisher task)
Timed task: five rules that wait by a rising item until it has risen, then pick it and bank it. They differ in the order:
  reflex_ready  the item worth most at its best      reflex_near  the nearest item      reflex_soon  the item that ends soonest
  reflex_rate   the most value per tick left         reflex_errands  anything that is not rising first, then as reflex_soon
  "Ends" and "ticks left" are read off what an agent is shown, never off the clock itself. The plain reflex picks on arrival.
  planner, planner_bag1, cheat_planner: the timed task's planners, one command at a time (timed_planners.py; there they
  are planner_shown, planner_shown_bag1, planner_known). The other fire-room tasks' planner is played by rooms_planners.py.

Run:    python -m fastenough.research.fire.run_tasks --task alarm --agents random reflex reflex_alarm --first 0 --rooms 50 --out fastenough/research/fire/results/tasks/alarm_000.csv
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import time
from pathlib import Path

import fastenough.tasks.fire  # noqa: F401
from fastenough.names import player_name
from fastenough.tasks.fire.agents import random_agent, reflex, reflex_choice
from fastenough.tasks.fire.alarm import AlarmRules
from fastenough.tasks.fire.env import TASKS, FireLab3DEnv, level_config
from fastenough.tasks.fire.extinguisher import ExtinguisherRules
from fastenough.tasks.fire.fire import BURNING
from fastenough.tasks.fire.flood import FloodRules
from fastenough.tasks.fire.glass import GlassRules
from fastenough.tasks.fire.items import SAVED
from fastenough.tasks.fire.people import PeopleRules
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.timed import TimedRules
from fastenough.tasks.fire.wind import VECTORS, WindRules

AGENTS = ("random", "reflex", "reflex_alarm", "reflex_step", "reflex_sweep", "reflex_wind", "reflex_wet",
          "reflex_items_first", "reflex_spray", "reflex_guard", "reflex_ratio", "reflex_batch",
          "reflex_ready", "reflex_near", "reflex_soon", "reflex_rate", "reflex_errands",
          "planner", "planner_bag1", "cheat_planner",
          "planner_moving_5", "planner_moving_20", "planner_moving_cut_5", "planner_moving_cut_20")
# The names timed_planners.py has for the three planners a command names planner, planner_bag1 and cheat_planner.
TIMED_PLANNERS = {"planner": "planner_shown", "planner_bag1": "planner_shown_bag1", "cheat_planner": "planner_known"}
COLUMNS = ["setting", "task", "room", "agent", "score", "ticks", "health", "died", "commands", "deadline", "door_shut",
           "trapped", "glass_steps", "glass_swept", "wind_turn", "embers", "wet_cells", "people_saved", "people_value", "sprays",
           "put_out", "swapped", "unfit", "plain_share", "timed_saved", "timed_value", "think_mean", "think_max", "seconds"]


def beyond_door(skills: Skills, cell) -> bool:
    """True for a cell on the far side of the partition from the safe strip (the rows below the doorway)."""
    door_row = min(j for _, j in skills.inner.door_cells)
    return cell[1] < door_row


def reflex_alarm(skills: Skills, log: list | None = None) -> list:
    """The reflex until the alarm sounds; then only items on the safe side, and home first with a load."""
    log = [] if log is None else log
    alarm = skills.alarm
    sounds = alarm.sounds_at if alarm is not None else float("inf")
    reflex(skills, log, until=sounds)  # until the alarm (finishes a pick or drop it has begun)
    if skills.over or alarm is None:
        return log
    if skills.carrying():
        result = skills.home()
        log.append(("home", None, skills.ticks, result))
    skip = {k for k in skills.live() if beyond_door(skills, skills.item_cell(k))}
    while not skills.over:
        todo = [k for k in skills.live() if k not in skip]
        if skills.carrying():
            result = skills.home()
            log.append(("home", None, skills.ticks, result))
            if not result.done:
                break
            continue
        if not todo:
            break
        k = max(todo, key=lambda q: skills.value(q))
        result = skills.get(k)
        log.append(("get", k, skills.ticks, result))
        if not result.done:
            skip.add(k)
    return log


def reflex_glass(skills: Skills, mode: str, log: list | None = None) -> list:
    """The reflex's choices (most valuable item first, bank after every pick, never into fire); when glass is the
    only thing in the way, mode "step" walks over it and mode "sweep" clears the pieces on the way first."""
    log = [] if log is None else log
    skip: set[int] = set()
    while not skills.over:
        choice = reflex_choice(skills, skip)
        if choice is None:
            break
        goal = skills.safe if choice[0] == "home" else skills.near(choice[1])
        act = (lambda glass: skills.home(glass=glass)) if choice[0] == "home" else (lambda glass: skills.get(choice[1], glass=glass))
        if skills.route(goal) is None and skills.route(goal, glass=True) is not None:
            if mode == "step":
                result = act(True)
                log.append((choice[0] + " over glass", choice[-1] if choice[0] == "get" else None, skills.ticks, result))
            else:
                for cell in [c for c in skills.route(goal, glass=True) if c in skills.glass.cells]:
                    cleared = skills.clear(cell)
                    log.append(("clear", cell, skills.ticks, cleared))
                    if not cleared.done:
                        break
                result = act(False)
                log.append((choice[0], choice[-1] if choice[0] == "get" else None, skills.ticks, result))
        else:
            result = act(False)
            log.append((choice[0], choice[-1] if choice[0] == "get" else None, skills.ticks, result))
        if not result.done:
            if choice[0] == "home":
                break  # trapped with the load, dead, or out of time
            if not skills.over:
                skip.add(choice[1])
    return log


def reflex_by(skills: Skills, rank, log: list | None = None, ready: bool = False) -> list:
    """The reflex with another order: bank after every pick, never into fire, and fetch the live item with the
    highest rank(k) (the nearer one on a tie). rank = value gives the reflex itself. ready (timed task): wait by a
    rising item until it has risen, then pick it."""
    log = [] if log is None else log
    skip: set[int] = set()
    while not skills.over:
        if skills.carrying():
            result = skills.home()
            log.append(("home", None, skills.ticks, result))
            if not result.done:
                break
            continue
        todo = [k for k in skills.live() if k not in skip]
        if not todo:
            break
        here = skills.cell()
        far = lambda k: abs(skills.item_cell(k)[0] - here[0]) + abs(skills.item_cell(k)[1] - here[1])
        k = max(todo, key=lambda q: (rank(q), -far(q)))
        result = skills.get(k, ready=ready)
        log.append(("get", k, skills.ticks, result))
        if not result.done and not skills.over:
            skip.add(k)
    return log


def ticks_left(skills: Skills, k: int) -> float:
    """Timed task: about how many ticks until item k is worth nothing, as an agent is shown it (the middle of the
    range). For an item with no running clock: the ticks left in the episode."""
    seen = skills.timed.seen(k, skills.ticks, skills.items.where[k])
    return sum(seen["ends"][-1]["ticks"]) / 2 if seen["running"] else skills.inner.fl.max_ticks - skills.ticks


def cells_from_robot(skills: Skills, k: int) -> int:
    here, there = skills.cell(), skills.item_cell(k)
    return abs(there[0] - here[0]) + abs(there[1] - here[1])


def reflex_ratio(skills: Skills, log: list | None = None) -> list:
    """The fire task's first fast rule: the reflex, but fetch the item with the most value per cell walked
    (value / (1 + cells from the robot)) instead of the most valuable one."""
    return reflex_by(skills, lambda k: skills.value(k) / (1 + cells_from_robot(skills, k)), log)


def reflex_batch(skills: Skills, log: list | None = None, near: int = 3) -> list:
    """The fire task's second fast rule: the reflex, but after a pick, also fetch any live item within `near` cells
    (walking, Manhattan) of the robot before going home, the most valuable first; never into fire."""
    log = [] if log is None else log
    skip: set[int] = set()
    while not skills.over:
        todo = [k for k in skills.live() if k not in skip]
        if skills.carrying():
            close = [k for k in todo if cells_from_robot(skills, k) <= near]
            if not close:
                result = skills.home()
                log.append(("home", None, skills.ticks, result))
                if not result.done:
                    break
                continue
            k = max(close, key=lambda q: (skills.value(q), -cells_from_robot(skills, q)))
        else:
            if not todo:
                break
            k = max(todo, key=lambda q: (skills.value(q), -cells_from_robot(skills, q)))
        result = skills.get(k)
        log.append(("get", k, skills.ticks, result))
        if not result.done and not skills.over:
            skip.add(k)
    return log


def downwind_threat(skills: Skills, k: int, within: int = 6) -> bool:
    """The fire is blowing towards item k: some burning cell lies within `within` cells upwind of it, more along the
    wind than across it."""
    (dx, dy), (ci, cj) = VECTORS[skills.wind.direction(skills.ticks)], skills.item_cell(k)
    for bi, bj in skills.fire.burning_cells():
        a, b = ci - bi, cj - bj
        along, across = a * dx + b * dy, abs(a * dy - b * dx)
        if 0 < along <= within and across <= along:
            return True
    return False


def near_water(skills: Skills, k: int) -> bool:
    i, j = skills.item_cell(k)
    wet, (nx, ny) = skills.flood.wet, skills.flood.wet.shape
    return any(wet[a, b] for a in range(max(0, i - 1), min(nx, i + 2)) for b in range(max(0, j - 1), min(ny, j + 2)))


def reflex_spray(skills: Skills, log: list | None = None) -> list:
    """The reflex; when its item is burning or no fire-free route reaches it, spray the item's cell first."""
    log = [] if log is None else log
    skip: set[int] = set()
    ex = skills.extinguisher
    while not skills.over:
        choice = reflex_choice(skills, skip)
        if choice is None:
            break
        if choice[0] == "home":
            result = skills.home()
            log.append(("home", None, skills.ticks, result))
            if not result.done:
                break
            continue
        k = choice[1]
        cell = skills.item_cell(k)
        for _ in range(ex.rules.charges):  # spray until the item is out of the fire and a fire-free route reaches it
            stuck = skills.fire.state[cell] == BURNING or skills.route(skills.near(k)) is None
            if not stuck or skills.over or (ex.held and ex.charges <= 0):
                break
            if skills.route(skills.near(k)) is not None:
                target = cell  # reachable but burning: put the item's own cell out
            else:
                path = skills.route(skills.near(k), cross=True)  # cut off: put out the first fire on the way
                target = next((c for c in path or [] if skills.fire.state[c] == BURNING), None)
                if target is None:
                    break
            sprayed = skills.douse(target)
            log.append(("spray", target, skills.ticks, sprayed))
            if not sprayed.done and sprayed.reason != "ok":
                break
        result = skills.get(k)
        log.append(("get", k, skills.ticks, result))
        if not result.done and not skills.over:
            skip.add(k)
    return log


def reflex_guard(skills: Skills, log: list | None = None, near: int = 2) -> list:
    """Take the extinguisher first; then, while charges last, put out the fire closing in on the most valuable item
    on the floor before fetching as the reflex does."""
    log = [] if log is None else log
    ex = skills.extinguisher
    got = skills.fetch()
    log.append(("take", None, skills.ticks, got))
    skip: set[int] = set()
    unguarded: set[int] = set()  # items a spray could not help: fetched as the reflex would
    while not skills.over:
        live = [k for k in skills.live() if k not in skip and k not in unguarded]
        if ex.held and ex.charges > 0 and live and not skills.carrying():
            best = max(live, key=skills.value)
            ci, cj = skills.item_cell(best)
            close = [c for c in skills.fire.burning_cells() if max(abs(c[0] - ci), abs(c[1] - cj)) <= near]
            if close:
                aim = min(close, key=lambda c: abs(c[0] - ci) + abs(c[1] - cj))
                sprayed = skills.douse(aim)
                log.append(("spray", aim, skills.ticks, sprayed))
                if sprayed.reason not in ("ok", "episode over"):
                    unguarded.add(best)  # could not get there to spray: no more tries for this item
                continue
        choice = reflex_choice(skills, skip)
        if choice is None:
            break
        if choice[0] == "home":
            result = skills.home()
            log.append(("home", None, skills.ticks, result))
            if not result.done:
                break
            continue
        result = skills.get(choice[1])
        log.append(("get", choice[1], skills.ticks, result))
        if not result.done and not skills.over:
            skip.add(choice[1])
    return log


class Batching:
    """The robot, but going home with a load first picks up every live item within `near` cells (walking, Manhattan)
    of it, the most valuable first, never into fire; people are not batched. Wrapped around Skills, it gives any fast
    rule the batching of `reflex_batch` (agent names ending in "+batch")."""

    def __init__(self, skills: Skills, near: int = 3) -> None:
        self._skills, self._near, self._failed = skills, near, set()

    def __getattr__(self, name):
        return getattr(self._skills, name)

    def home(self, *args, until: float = float("inf"), **kwargs):
        s = self._skills
        while not s.over and s.ticks < until and not s.items.with_person():
            close = [k for k in s.live() if k not in self._failed and not s.items.is_person(k)
                     and cells_from_robot(s, k) <= self._near]
            if not close:
                break
            k = max(close, key=lambda q: (s.value(q), -cells_from_robot(s, q)))
            if not s.get(k, until=until).done:
                self._failed.add(k)
        return s.home(*args, until=until, **kwargs)


def run_agent(skills: Skills, agent: str, room: int = 0) -> list:
    """Run `agent` from wherever the episode is now until it stops. Returns its log. "name+batch" is the agent `name`
    with batching (class Batching)."""
    if agent.endswith("+batch"):
        return run_agent(Batching(skills), agent[: -len("+batch")], room)
    if agent == "random":
        return random_agent(skills, 10_000 + room)
    if agent in TIMED_PLANNERS or agent.startswith("planner_"):  # timed task only
        from fastenough.research.fire.timed_planners import run  # pylint: disable=import-outside-toplevel
        return run(skills, TIMED_PLANNERS.get(agent, agent))
    if agent == "reflex":
        log = reflex(skills)
    elif agent == "reflex_alarm":
        log = reflex_alarm(skills)
    elif agent in ("reflex_step", "reflex_sweep"):
        log = reflex_glass(skills, agent.split("_")[1]) if skills.glass is not None else reflex(skills)
    elif agent == "reflex_wind":
        log = reflex_by(skills, lambda k: skills.value(k) * (2 if downwind_threat(skills, k) else 1)) if skills.wind else reflex(skills)
    elif agent == "reflex_wet":
        log = reflex_by(skills, lambda k: skills.value(k) * (2 if near_water(skills, k) else 1)) if skills.flood else reflex(skills)
    elif agent == "reflex_items_first":
        log = reflex_by(skills, lambda k: skills.value(k) - (1000 if skills.items.is_person(k) else 0))
    elif agent == "reflex_ratio":
        log = reflex_ratio(skills)
    elif agent == "reflex_batch":
        log = reflex_batch(skills)
    elif agent == "reflex_guard":
        log = reflex_guard(skills) if skills.extinguisher is not None else reflex(skills)
    elif agent in TIMED_RANKS:
        log = reflex_by(skills, lambda k: TIMED_RANKS[agent](skills, k), ready=True) if skills.timed is not None else reflex(skills)
    else:
        log = reflex_spray(skills) if skills.extinguisher is not None else reflex(skills)
    return log


def best(skills: Skills, k: int) -> float:
    """What item k is worth at its best from here on: its full value while it rises, else what it is worth now."""
    return skills.items.start[k] if skills.timed.rising(k, skills.ticks) else skills.value(k)


TIMED_RANKS = {  # the timed task's rules: what each fetches first (reflex_by fetches the highest)
    "reflex_ready": best,
    "reflex_near": lambda s, k: -cells_from_robot(s, k),
    "reflex_soon": lambda s, k: -ticks_left(s, k),
    "reflex_rate": lambda s, k: best(s, k) / max(1.0, ticks_left(s, k)),
    "reflex_errands": lambda s, k: (not s.timed.rising(k, s.ticks), -ticks_left(s, k)),
}
VARIANT = {"fire": None, "alarm": "reflex_alarm", "glass": "reflex_step", "wind": "reflex_wind", "flood": "reflex_wet",
           "people": "reflex_items_first", "extinguisher": "reflex_guard",
           "combo": "reflex_alarm", "burst": "reflex_wet", "lockdown": "reflex_alarm", "timed": "reflex_ready"}  # each task's fast-rule variant


def play(env, skills: Skills, task: str, room: int, agent: str) -> dict:
    env.reset(seed=room)
    skills.start()
    began = time.perf_counter()
    log = run_agent(skills, agent, room)
    inner, health = skills.inner, skills.info.get("health", 100.0)
    row = {"task": task, "room": room, "agent": agent, "score": round(skills.score(), 4), "ticks": skills.ticks,
           "health": health, "died": health <= 0, "commands": len(log), "seconds": round(time.perf_counter() - began, 2)}
    if inner.alarm is not None:
        cell = skills.cell()
        row.update(deadline=inner.alarm.deadline, door_shut=inner.door_closed,
                   trapped=inner.door_closed and beyond_door(skills, cell))
    if inner.glass is not None:
        row.update(glass_steps=inner.glass.steps_on, glass_swept=inner.glass.swept)
    if inner.wind is not None:
        row.update(wind_turn=inner.wind.turn_at, embers=inner.wind.embers)
    if inner.flood is not None:
        row.update(wet_cells=int(inner.flood.wet.sum()))
    it = inner.items
    if it.people is not None:
        people = range(it.rules.count, len(it.cells))
        row.update(people_saved=sum(it.where[k] == SAVED for k in people),
                   people_value=round(sum(it.value[k] for k in people if it.where[k] == SAVED), 3))
    if inner.extinguisher is not None:
        ex = inner.extinguisher
        row.update(sprays=ex.rules.charges - ex.charges, put_out=ex.put_out)
    thought = [entry[4] for entry in log if len(entry) == 5]  # seconds per decision, where the agent logs them
    if thought:
        row.update(think_mean=round(sum(thought) / len(thought), 4), think_max=round(max(thought), 4))
    if inner.timed is not None:  # plain_share: the score of fetching the plain items and nothing else
        timed = [k for k, kind in enumerate(inner.timed.kinds) if kind != "plain"]
        row.update(swapped=inner.timed.swapped, unfit=inner.timed.unfit,
                   plain_share=round(1 - sum(it.start[k] for k in timed) / sum(it.start), 4),
                   timed_saved=sum(it.where[k] == SAVED for k in timed),
                   timed_value=round(sum(it.value[k] for k in timed if it.where[k] == SAVED), 3))
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="fire", choices=TASKS)
    ap.add_argument("--agents", nargs="+", type=player_name, default=list(AGENTS), choices=AGENTS + tuple(a + "+batch" for a in AGENTS[1:]))
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--items", type=int, default=8)
    ap.add_argument("--out", required=True)
    ap.add_argument("--setting", default="main", help="a name for the rule settings, written in every row")
    ap.add_argument("--glass-count", type=int, default=GlassRules.count)
    ap.add_argument("--glass-damage", type=float, default=GlassRules.damage)
    ap.add_argument("--sweep-ticks", type=int, default=GlassRules.sweep_ticks)
    ap.add_argument("--no-doorway-glass", action="store_true")
    ap.add_argument("--alarm-range", type=int, nargs=2, default=None, help="default: the task's own")
    ap.add_argument("--alarm-warning", type=int, default=None)
    ap.add_argument("--alarm-effect", default=None, choices=["door", "end"])
    ap.add_argument("--wind-strength", type=float, default=WindRules.strength)
    ap.add_argument("--wind-range", type=int, nargs=2, default=[WindRules.earliest, WindRules.latest])
    ap.add_argument("--wind-steady", action="store_true", help="the wind never turns")
    ap.add_argument("--wind-sideways", type=float, default=WindRules.sideways)
    ap.add_argument("--wind-ember", type=float, default=WindRules.ember)
    ap.add_argument("--flood-spread", type=float, default=None, help="default: the task's own")
    ap.add_argument("--flood-slow", type=float, default=None)
    ap.add_argument("--flood-drain", type=float, default=None)
    ap.add_argument("--people-count", type=int, default=PeopleRules.count)
    ap.add_argument("--people-value", type=float, default=PeopleRules.value)
    ap.add_argument("--people-slow", type=float, default=PeopleRules.slow)
    ap.add_argument("--people-anywhere", action="store_true", help="people anywhere, not only beyond the doorway")
    ap.add_argument("--ext-charges", type=int, default=ExtinguisherRules.charges)
    ap.add_argument("--ext-spray-ticks", type=int, default=ExtinguisherRules.spray_ticks)
    ap.add_argument("--ext-radius", type=int, default=ExtinguisherRules.radius)
    ap.add_argument("--ext-anywhere", action="store_true", help="the extinguisher lies anywhere (the first setting), not by the start")
    ap.add_argument("--ext-for-good", action="store_true", help="sprays put fire out for good, the source too (the first setting)")
    ap.add_argument("--timed-exact", action="store_true", help="the twin of the timed task: the same clocks, exact times shown")
    args = ap.parse_args(argv)
    planners = [a for a in args.agents if a in TIMED_PLANNERS or a.startswith("planner_")]
    if planners and args.task != "timed":  # without this the run stops inside the timed planner with an AttributeError
        ap.error(f"{', '.join(planners)}: in this command the planners play the timed task only. The planner of the "
                 f"{args.task} task is played by: python -m fastenough.research.fire.rooms_planners --task {args.task} --agent planner")
    cfg = level_config(2, num_items=args.items, task=args.task)
    if cfg.glass:
        cfg = dataclasses.replace(cfg, glass=GlassRules(count=args.glass_count, damage=args.glass_damage,
                                                        sweep_ticks=args.sweep_ticks, doorway=not args.no_doorway_glass))
    if cfg.alarm:
        # dataclasses.replace keeps what the command line does not set (lockdown's hidden, rare alarm; Dec 2 fix)
        given = {"warning": args.alarm_warning, "effect": args.alarm_effect,
                 **({"earliest": args.alarm_range[0], "latest": args.alarm_range[1]} if args.alarm_range else {})}
        cfg = dataclasses.replace(cfg, alarm=dataclasses.replace(cfg.alarm, **{k: v for k, v in given.items() if v is not None}))
    if cfg.wind:
        cfg = dataclasses.replace(cfg, wind=WindRules(strength=args.wind_strength, earliest=args.wind_range[0],
                                                      latest=args.wind_range[1], turns=not args.wind_steady,
                                                      sideways=args.wind_sideways, ember=args.wind_ember))
    if cfg.flood:
        # keeps the burst's onset: before Dec 2 a new FloodRules dropped it, so "burst" here was the flood task
        given = {"p_spread": args.flood_spread, "slow": args.flood_slow, "drain": args.flood_drain}
        cfg = dataclasses.replace(cfg, flood=dataclasses.replace(cfg.flood, **{k: v for k, v in given.items() if v is not None}))
    if cfg.people:
        cfg = dataclasses.replace(cfg, people=PeopleRules(count=args.people_count, value=args.people_value,
                                                          slow=args.people_slow, beyond_door=not args.people_anywhere))
    if cfg.extinguisher:
        cfg = dataclasses.replace(cfg, extinguisher=ExtinguisherRules(charges=args.ext_charges, spray_ticks=args.ext_spray_ticks,
                                                                      radius=args.ext_radius, near_start=not args.ext_anywhere,
                                                                      source_burns=not args.ext_for_good))
    if cfg.timed:
        cfg = dataclasses.replace(cfg, timed=TimedRules(exact=args.timed_exact))
    env = FireLab3DEnv(firelab_config=cfg, realistic_bg=False)
    skills = Skills(env)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for room in range(args.first, args.first + args.rooms):
            for agent in args.agents:
                row = {"setting": args.setting, **play(env, skills, args.task, room, agent)}
                writer.writerow(row)
                f.flush()
                print(row, flush=True)
    env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
