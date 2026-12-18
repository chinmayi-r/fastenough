"""The planner for the simulator: the rule check's exhaustive search, counted, on a board built from what the robot sees.

Two pieces (PLAN.md section 6, chunk 6a):
  plan(world, state)   a copy of gate.plan that also counts its search steps (one step = one state expanded).
                       gate.py itself is not touched (CR, Nov 23, decision 1); test_planner.py holds the copy
                       to the original.
  board_from(skills)   the rule check's board (gate.World, gate.State) built from the simulator's present state:
                       which cells burn now, each item's value now and at reset, the robot's cell, health, bag
                       and banked value. The future fire is the rule check's forecast (gate.forecast: the front
                       advances one cell per 30 ticks at p = 0.015).

Since Dec 18 2026 a board made from a room also says so (world.room), and on such a board the plan counts a walk as
the room plays it (act below, on driving.py), not as gate.act counts it:
  - the base starts half a cell beside its cell's centre, so the first step takes 2 or 6 ticks, not 4;
  - health is taken tick by tick in the cell the base is in, after the fire has spread, so leaving a burning cell
    costs health and a cell that catches fire as the tick ends does too.
gate.py is closed and unchanged: on the rule check's own board (agents.GateSkills) the plan still counts with
gate.act, which is exact there, and test_planner.py still holds the search to gate.plan on that board.
"""

from __future__ import annotations

import copy
import math

from fastenough.tasks.fire import driving, gate
from fastenough.tasks.fire.fire import BLOCKED, BURNING
from fastenough.tasks.fire.items import BAG, FLOOR, SAVED


def stand(w: gate.World, s: gate.State, n: int) -> None:
    """gate.spend as the room does it: a tick costs health if the cell burns when the tick ends (driving.fire_ticks)."""
    s.hp -= w.task.hp_loss * driving.fire_ticks(w.burn.get(s.pos, math.inf), s.t, n)
    s.t += n


def path_of(w: gate.World, s: gate.State, action: tuple) -> list | None:
    """The cells the plan walks through for `action` from state s (gate.route with foresight). None: no way."""
    kind, k, cross = action
    goal = gate.within_reach(w, k) if kind == "get" else (lambda c: c in w.safe)
    return gate.route(w, s.pos, s.t, goal, cross, True)


def act(w: gate.World, s: gate.State, action: tuple) -> bool:
    """gate.act with foresight, counted as the room plays it. For a board made from a room (w.room is set).
    s.xy is the exact point the base is at (board_from sets it; None: the centre of s.pos)."""
    kind, k, _ = action
    path = path_of(w, s, action)
    if path is None:
        return False
    grid, step = w.room
    x, y = getattr(s, "xy", None) or grid.center_of(*s.pos)
    for cell in path:
        x, y, s.t, s.hp = driving.drive(grid, step, w.task.hp_loss, w.burn, x, y, s.t, s.hp, cell)
        s.pos = cell
        if gate.over(w, s):
            return False
    s.xy = (x, y)
    if kind == "get":  # gate.pick
        if (s.carrying and not w.task.bag) or k in s.taken:
            return False
        stand(w, s, w.task.pick_ticks)
        s.taken, s.carrying, s.held = s.taken | {k}, s.carrying + 1, s.held + gate.value(w, k, s.t)
    else:  # gate.drop
        if not s.carrying:
            return False
        stand(w, s, gate.DROP_TICKS)
        if not gate.over(w, s):
            s.saved += s.held
        s.held, s.carrying = 0.0, 0
    return not gate.over(w, s)


def plan(w: gate.World, start: gate.State, foresight: bool = True, cross_fire: bool = True, max_bag: int | None = None,
         as_room: bool | None = None) -> tuple:
    """Exhaustive search from `start` in world w. Returns (most value banked, the actions in order, search steps).

    as_room: count each action as the room plays it (act above) or as the rule check does (gate.act). None: as the
             room if the board was made from one (board_from), else as the rule check.

    cross_fire=False: no action of the plan may walk through fire, which is what the reflex is held to (A94).
    max_bag: the most items the plan may carry before it must bank. None = any number (the rule check's planner).
             1 = bank after every pick, which is the reflex's own caution: the guarded planner (A97). The reflex's
             sequence is then one of the plans searched, so on the forecast the plan is never worth less than it.
    """
    best, first, fronts, steps = start.saved, (), {}, 0
    as_room = (getattr(w, "room", None) is not None and foresight) if as_room is None else as_room

    def search(s: gate.State, done: tuple) -> None:
        nonlocal best, first, steps
        steps += 1  # the one line gate.plan does not have
        if s.saved > best:
            best, first = s.saved, done
        todo = gate.live(w, s)
        if s.saved + s.held + sum(gate.value(w, k, s.t) for k in todo) <= best:
            return  # even banking everything left cannot beat the best found so far
        labels = fronts.setdefault((s.taken, s.pos, s.carrying), [])
        if any(t <= s.t and hp >= s.hp and held >= s.held and saved >= s.saved for t, hp, held, saved in labels):
            return  # same items taken, same place, and an earlier visit was at least as good in every way
        labels.append((s.t, s.hp, s.held, s.saved))
        room_in_bag = (w.task.bag or not s.carrying) and (max_bag is None or s.carrying < max_bag)
        options = [("get", k) for k in sorted(todo, key=lambda k: -gate.value(w, k, s.t))] if room_in_bag else []
        for kind, k in options + ([("home", None)] if s.carrying else []):
            seen = set()
            for cross in ((False, True) if cross_fire else (False,)):
                s2 = copy.copy(s)
                done_it = act(w, s2, (kind, k, cross)) if as_room else gate.act(w, s2, (kind, k, cross), foresight)
                if done_it and (s2.t, s2.hp) not in seen:
                    seen.add((s2.t, s2.hp))
                    search(s2, done + ((kind, k, cross),))

    search(copy.copy(start), ())
    return best, first, steps


def board_from(skills, caution: float = 1.0) -> tuple:
    """(gate.World, gate.State): the forecast board as seen from the simulator right now.

    caution: how much faster than its average the fire is assumed to spread in the forecast (1.0 = the rule check's
    forecast, one cell per 30 ticks; 1.5 = one cell per 20 ticks). A cautious planner banks and secures items earlier (A97).
    """
    fire, items, fl = skills.fire, skills.items, skills.inner.fl
    rules, now = items.rules, skills.ticks
    task = gate.Task(
        items=rules.count, layout="one_wide", clearance=True, hp_loss=fl.health_loss_per_tick, values=rules.values,
        pick_ticks=rules.pick_ticks, drain=rules.drain, end_coverage=fl.end_coverage, bag=True, reach=rules.reach,
        p_spread=fire.config.p_spread * caution, max_ticks=fl.max_ticks,
    )
    nx, ny = fire.config.shape
    burn = {(i, j): (now if fire.state[i, j] == BURNING else math.inf)
            for i in range(nx) for j in range(ny) if fire.state[i, j] != BLOCKED}
    for k, cell in enumerate(items.cells):  # how long an item has burned is read off the value it has lost
        if items.where[k] == FLOOR and burn[cell] <= now:
            burn[cell] = now - round((1.0 - items.value[k] / items.start[k]) / rules.drain)
    seen = gate.build(task, burn, list(items.cells), list(items.start), skills.cell())
    state = gate.State(
        pos=skills.cell(), t=now, hp=skills.info.get("health", fl.health), held=items.total(BAG),
        carrying=items.where.count(BAG), saved=items.total(SAVED),
        taken=frozenset(k for k, place in enumerate(items.where) if place != FLOOR),
    )
    pose = skills.inner.robot.base.get_pose()
    state.xy = (float(pose.x), float(pose.y))  # the exact point: at reset it is half a cell beside the cell's centre
    world = gate.forecast(seen, now)
    world.room = (fire, fl.max_base_step)  # this board is a room's: the plan counts a walk as the room plays it
    return world, state
