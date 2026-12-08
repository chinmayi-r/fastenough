"""The planner of the bench task (idea 6): the best line of commands found in a room whose moments are all given.

Foresight uses it with the true moments (unfair, an upper reference). The players that plan once use it with
guessed moments. It is not proven to find the best play: it keeps only the `width` most promising lines.
"""

from __future__ import annotations

import dataclasses

from fastenough.design.bench_grid import BAG, FLASK, RUINED, THERE, saved, step


def taking(room, state, k: int, timed: bool) -> list:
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
    walk, wait = [("fetch", k)] if under != state else [], room.hidden[k] - under.tick
    return walk + ([("wait", wait)] if wait > 0 else []) + [("grab", k)]


def best_plan(room, state, width: int = 200, timed: bool = False) -> tuple:
    """(value on the strip, [(the tick it starts, command)]) of the best line found in a room whose moments are all
    given: the true ones for foresight, guessed ones otherwise. Lines are made of ("fetch", k) and ("home",) only
    (with auto_grab off: see `taking`; timed=True only when the moments are the true ones); a fetch that would not
    get its item is not tried. After each command only the `width` most promising lines are kept (value saved, plus
    0.9 of the value in the bag, less half the room's value per run for the time used).
    It plans as if no walk were ever cut (cut_walk): a cut walk only means being asked again on the way."""
    room = dataclasses.replace(room, cut_walk=False)
    rate, value = 0.5 * room.total / room.end, [it.value for it in room.items]
    start = saved(room, state)
    best, front = (start, state.tick, []), [(state, [])]
    while front:
        found = {}
        for s, line in front:
            carried = sum(w in (BAG, RUINED) for w in s.where)
            options = [taking(room, s, k, timed) for k, w in enumerate(s.where) if w == THERE] if carried < room.bag else []
            for commands in options + ([[("home",)]] if carried else []):
                after, done = s, []
                for command in commands:
                    done.append((after.tick, command))
                    after = step(room, after, command)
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
