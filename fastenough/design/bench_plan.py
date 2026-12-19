"""The planner of the bench task (idea 6): the best line of commands found in a room whose moments are all given.

Foresight uses it with the true moments (unfair, an upper reference). The players that plan once use it with
guessed moments. It is not proven to find the best play: it keeps only the `width` most promising lines.

With auto_grab off and take_early off a list made by `best_plan(..., timed=False)` holds no command for a flask
(`taking`): THE PLAYERS THAT USE SUCH A LIST NEVER TRY A BLIND GRAB. The one thing a list can do there is a grab
timed to the last tick of a flask's shown range, which can never ruin the flask and catches it if its wobble began
in the last wobble - grab + 1 ticks of the range (6 today). `blind_room` builds the room in which best_plan plans
such a list; bench_slow.list_once plays it. The existing lists are not changed by it. (The second review of
Dec 8, 2026, part 3 b and "must fix" 2.)
"""

from __future__ import annotations

import dataclasses

from fastenough.design.bench_grid import BAG, FLASK, RUINED, THERE, saved, step


def taking(room, state, k: int, timed: bool, steps=None) -> list:
    """The commands by which a list takes item k from `state`. With auto_grab on, or a plain item: one fetch.
    With auto_grab off a flask needs the player's own grab. Version 1: a grab on arrival. Version 2: the grab must be
    given during the wobble, so a list can do it only if the moment is known (timed, for foresight): walk under it,
    wait until its wobble starts, grab. Not timed: no commands, a list cannot catch it."""
    if room.items[k].kind != FLASK or room.auto_grab:
        return [("fetch", k)]
    if room.take_early:
        return [("grab", k)]
    if not timed:
        return []
    under = step(room, state, ("fetch", k))
    if steps is not None:
        steps.step()
    walk, wait = [("fetch", k)] if under != state else [], room.hidden[k] - under.tick
    return walk + ([("wait", wait)] if wait > 0 else []) + [("grab", k)]


def blind_room(room, state):
    """The room in which a list of blind grabs is planned, built from a player's own model `room` (bench_grid.room_from)
    and never from the true moments. Every flask still on the bench is given the last tick of its shown range as its
    moment, so that best_plan(..., timed=True) writes "walk under it, wait until that tick, grab" for it. Its value
    is multiplied by the chance that such a grab catches it: (wobble - grab + 1) / (the ticks of its range still to
    come), at most 1, counting every tick of the range as equally likely, which is how make_room draws them. So a
    flask is worth to the planner what a blind grab brings on average. What this leaves out: the planner counts a
    caught flask's place in the bag every time, and a grab begun up to wobble - grab ticks late at full chance."""
    slack, items, hidden = room.wobble - room.grab, [], []
    for item, where, moment in zip(room.items, state.where, room.hidden):
        if item.kind == FLASK and where == THERE:
            left = max(1, item.hi - max(item.lo, state.tick + 1) + 1)
            item, moment = item._replace(value=item.value * min(1.0, (slack + 1) / left)), item.hi
        items.append(item)
        hidden.append(moment)
    return dataclasses.replace(room, items=tuple(items), hidden=tuple(hidden))


def best_plan(room, state, width: int = 200, timed: bool = False, steps=None) -> tuple:
    """(value on the strip, [(the tick it starts, command)]) of the best line found in a room whose moments are all
    given: the true ones for foresight, guessed ones otherwise. Lines are made of ("fetch", k) and ("home",) only
    (with auto_grab off: see `taking`; timed=True only when the moments are the true ones); a fetch that would not
    get its item is not tried. After each command only the `width` most promising lines are kept (value saved, plus
    0.9 of the value in the bag, less half the room's value per run for the time used).
    It plans as if no walk were ever cut (cut_walk): a cut walk only means being asked again on the way.
    `steps` (bench_search.Steps or anything with step()) counts every command played forward (every call of step
    here and in taking); it changes nothing else."""
    room = dataclasses.replace(room, cut_walk=False)
    rate, value = 0.5 * room.total / room.end, [it.value for it in room.items]
    start = saved(room, state)
    best, front = (start, state.tick, []), [(state, [])]
    while front:
        found = {}
        for s, line in front:
            carried = sum(w in (BAG, RUINED) for w in s.where)
            options = [taking(room, s, k, timed, steps) for k, w in enumerate(s.where) if w == THERE] if carried < room.bag else []
            for commands in options + ([[("home",)]] if carried else []):
                after, done = s, []
                for command in commands:
                    done.append((after.tick, command))
                    after = step(room, after, command)
                    if steps is not None:
                        steps.step()
                if after.where == s.where:  # the item was not got, or the run ended on the way
                    continue
                key = (after.cell, after.where)
                if key not in found or after.tick < found[key][0].tick:
                    found[key] = (after, line + done)
        for after, line in found.values():
            now = saved(room, after)
            if now > best[0] or (now == best[0] and now > start and after.tick < best[1]):  # as much, sooner
                best = (now, after.tick, line)
        promise = lambda f: saved(room, f[0]) + 0.9 * sum(v for v, w in zip(value, f[0].where) if w == BAG) - rate * f[0].tick
        front = sorted(found.values(), key=promise, reverse=True)[:width]
    return best[0], best[2]
