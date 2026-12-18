"""The three agents that plan: one loop, two switches. A port of gate.thinker onto a body (chunk 6b).

  commit False, moving False   plan before every action, standing still while it thinks ("always").
  commit True,  moving False   plan once and follow the plan; think again only when an action cannot be carried out
                               or the plan has run out ("commit").
  commit True,  moving True    as commit, but the reflex acts while the plan is being made ("moving", the
                               reflex-while-planning agent).
None of the three is RRARA (Zheng et al. 2025): RRARA version 1 is a rule that acts plus a language model that
checks the rule's action in the background; its spec for this task is PLAN.md section 7 (CR, Nov 23).
Each thought is costed by a Clock (fastenough/tasks/fire/clock.py) and recorded with what the agent saw, for the saved games.
"""

from __future__ import annotations

import copy
import time

from fastenough.tasks.fire import gate
from fastenough.tasks.fire.agents import reflex
from fastenough.tasks.fire.clock import Clock
from fastenough.tasks.fire.planner import act, path_of, plan
from fastenough.tasks.fire.skills import Result


def seen(world: gate.World, state: gate.State) -> dict:
    """What the agent knows when a thought begins, as plain numbers and lists (one record of a saved game)."""
    now = state.t
    return {
        "tick": now, "cell": list(state.pos), "health": state.hp, "carrying": state.carrying, "held": state.held,
        "saved": state.saved, "taken": sorted(state.taken), "end_forecast": world.t_end,
        "items": [{"id": k, "cell": list(world.cells[k]), "start": world.values[k], "value": round(gate.value(world, k, now), 4)}
                  for k in range(len(world.cells))],
        "burning": sorted(list(c) for c, lit in world.burn.items() if lit <= now),
    }


def follow(body, world: gate.World, counted: gate.State, action: tuple) -> Result:
    """One action of a plan, walked the plan's own way: cell by cell, then the pick or the drop. `counted` is the
    plan's own count of the state; it is moved on to after this action, for the next one's way.

    Until Dec 18 2026 the action itself was handed over (body.get, body.home) and the walk skill chose its own way,
    which the plan had not counted. Now the room walks the cells the plan counted, so on a board that knows the fire
    the plan's tick and health are the room's (research/fire/tests/test_rooms_grid.py)."""
    kind, k, cross = action
    path = path_of(world, counted, action)
    act(world, counted, action)
    if path is None:
        return body.get(k, cross) if kind == "get" else body.home(cross)
    since = body.ticks
    for cell in path:
        walked = body.walk(lambda c, cell=cell: c == cell, cross)
        if not walked.done:
            return Result(body.ticks - since, False, walked.reason)
    done = (body.pick(k) if kind == "get" else body.drop()).done
    return Result(body.ticks - since, done, "ok" if done else "episode over" if body.over else "refused")


def thinker(body, clock: Clock, commit: bool = False, moving: bool = False, log: list | None = None,
            thoughts: list | None = None, allow_fire: bool = True, max_bag: int | None = None, caution: float = 1.0) -> list:
    """Run one episode. Commands go to `log` as in fastenough.tasks.fire.agents; one dict per thought goes to `thoughts`."""
    log = [] if log is None else log
    thoughts = [] if thoughts is None else thoughts
    predict = gate.reflex_until if moving else gate.stand  # what the body is expected to do during the thought
    clock.start()
    while not body.over:
        before, began = body.ticks, time.perf_counter()
        believed, state = body.believe(caution)
        record = {"seen": seen(believed, state), "estimate": clock.estimate(len(gate.live(believed, state)))}
        was = state.pos
        predict(believed, state, before + record["estimate"])  # where the robot should be when the thought ends
        if state.pos != was:
            state.xy = None  # the reflex is expected to have moved it: counted from that cell's centre
        value, actions, steps = plan(believed, state, cross_fire=allow_fire, max_bag=max_bag)
        record.update(clock.cost(time.perf_counter() - began, steps), plan=[list(a) for a in actions], plan_value=value)
        thoughts.append(record)
        if not actions and not body.carrying():
            break  # nothing in the forecast is worth going for
        until = before + record["charged"]  # the thought takes place in the world: the fire advances meanwhile
        if moving:
            reflex(body, log, until=until)
        if not body.over:
            body.wait(max(0, until - body.ticks))
        of_room, counted = hasattr(body, "inner"), copy.copy(state)  # a room's skills, not the rule check's own
        for kind, k, cross in (actions or (("home", None, allow_fire),))[: None if commit else 1]:
            if body.over:
                break
            if of_room:
                result = follow(body, believed, counted, (kind, k, cross))
            else:  # the rule check's own board: gate.thinker hands the action over, and this is its port
                result = body.get(k, cross) if kind == "get" else body.home(cross)
            log.append((kind, k, body.ticks, result))
            if not result.done:
                break  # blocked, or the item is gone: back to thinking
        if body.ticks == before:
            body.wait(1)
    return log


AGENTS = {  # name -> the two switches
    "always": {"commit": False, "moving": False},
    "commit": {"commit": True, "moving": False},
    "moving": {"commit": True, "moving": True},
}
