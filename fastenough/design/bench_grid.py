"""The grid version of "an object about to fall off a counter" (CR's task doc, idea 6): the rules. No simulator.

Paper design: results/tasks_dec08/doc_ideas_A.md, section "Idea 6". A lab bench is the top wall (row 0). Flasks stand
on it and each starts to wobble at a hidden tick, wobbles for `wobble` ticks and is then gone. The robot grabs a flask
from the floor cell under it. Plain items lie on the floor and never change. Column 0 is the safe strip. Cells are
(column, row) from the top left. Time is in ticks, 10 ticks = 1 second. Score: value on the strip at the end / all value.

Settings (fields of Room; example_room and make_room take each by name):
  take_early  False  False = version 2: a flask can be caught only while it wobbles; grabbed earlier it is ruined
                     (worth nothing, and it still fills a place in the bag). True = version 1, the doc as worded: a
                     flask can be taken at full value at any time before its wobble ends.
  wobble      10     ticks a flask wobbles before it is gone
  grab        5      ticks a grab takes; it must END inside the wobble, so it must start by wobble start + wobble - grab
  reach       0      how many cells to the side of the cell under a flask the robot may stand to grab it
  bag         3      places in the bag
  step        4      ticks to walk one cell          pick  10   ticks to pick a plain item          end  500  the run
  cut_walk    False  False = today's rule: a command is never interrupted. True: when a wobble starts during a walk,
                     the walk ends at the next cell reached and the player is asked again (a pick, a grab, a wait and
                     standing under a flask are still never cut). THE SIMULATOR'S RUNNER CANNOT DO THIS TODAY.
  auto_grab   True   True = today's rule: ("fetch", k) on a flask stands under it and grabs by itself when it wobbles.
                     False: "fetch" on a flask only walks under it. Given again there it changes nothing, so it costs
                     one tick and the player is asked every tick. The flask is caught only by the player's own
                     ("grab", k), which must start no earlier than the wobble and at most wobble - grab ticks
                     after its start (5 ticks today). So the player's own answer time decides the catch.
  make_room only (bench_rooms.py; they are not fields of Room and no player sees them):
    range_widths (80, 140)  the least and most ticks a shown range is wide. A shown range is cut at tick end - 100.
    n_flasks 5, n_plain 5, size (14, 8), draw 0 (draws only the hidden moments again)
    pair_overlap None, pair_within None   None = today's rooms. A chance p: two neighbouring flasks tip together.

Commands (tuples). A command runs to its end; the player is asked again only then.
  ("fetch", k)  walk the shortest way to item k, then: a plain item, pick it. A flask, take_early False: stand under
                it until it wobbles, then grab. A flask, take_early True: grab on arrival. A flask, auto_grab False
                (either version): nothing more, the command ends on arrival.
  ("grab", k)   a flask only: walk under it and grab at once, without waiting (ruins it if early and take_early False)
  ("go", cell)  walk to a floor cell          ("home",)  walk to the nearest strip cell and put the bag down there
  ("wait", n)   stand n ticks, n >= 1. A player that stands under the bench gives short waits and is asked after each.

Conventions the paper design did not write down. Each can move a score (attack_on_round2.md, finding 5):
  - Items are saved only by "home". Walking onto the strip with "go" saves nothing (as the paper's calculator).
    Putting the bag down takes no time: "home" given on a strip cell saves the bag in the same tick.
  - Equally near strip cells or standing cells: the one listed first (the strip is listed top to bottom).
  - Equally short ways: the first of up, right, down, left that is one step nearer. It matters only with cut_walk.
  - A grab or pick that cannot end by tick `end` does not happen. A flask reached too late to grab: the command ends
    on arrival with nothing. A command that changes nothing at all costs one tick (the built random play's rule).
  - With cut_walk the walk also ends if the wobble started during its last step: then no pick, grab or put-down begins.
"""

from __future__ import annotations

from typing import NamedTuple

from fastenough.design.bench_rooms import (BAG, FLASK, GONE, PLAIN, RUINED, SAVED, SETTINGS, THERE, WASTED,  # noqa: F401
                                           Item, Room, example_room, make_room, moments, nearest, path, ways)


class State(NamedTuple):
    tick: int
    cell: tuple
    where: tuple  # for each item one of THERE, BAG, RUINED (in the bag, worth nothing), SAVED, GONE, WASTED (ruined, put down)


class Game(NamedTuple):
    score: float
    caught: int  # flasks grabbed while they wobbled (whether or not they reached the strip)
    tipped: int  # flasks that wobbled on the bench during the run: caught, or gone by the end
    commands: list  # (the tick it began, the command, the tick it ended)
    state: State


def observe(room: Room, state: State, unfair: bool = False) -> dict:
    """All a player may see. Every player decides from this alone. The hidden moments are not in it: a flask shows its
    range, and `since` (the tick its wobble began) only once it wobbles. unfair=True adds them, for foresight only.
    Keys: tick, robot (its cell), items (for each: id, kind, cell, stand, value, range, where, since), floor, strip,
    size, in_bag (the ids of the items carried), saved, total, and every setting by its name (bag = places in the bag).
    These keys and no others: test_bench_grid.py holds the exact list."""
    items = tuple({"id": k, "kind": it.kind, "cell": it.cell, "stand": room.stands[k], "value": it.value,
                   "range": (it.lo, it.hi) if it.kind == FLASK else None, "where": state.where[k],
                   "since": room.hidden[k] if it.kind == FLASK and state.where[k] == THERE and room.hidden[k] <= state.tick
                   else None} for k, it in enumerate(room.items))
    obs = {"tick": state.tick, "robot": state.cell, "items": items, "floor": room.floor, "strip": room.strip,
           "size": room.size, "in_bag": tuple(k for k, w in enumerate(state.where) if w in (BAG, RUINED)),
           "saved": saved(room, state), "total": room.total}
    obs.update({name: getattr(room, name) for name in SETTINGS})
    if unfair:
        obs["hidden"] = room.hidden
    return obs


def room_from(obs: dict, guess) -> tuple:
    """(room, state) rebuilt from an observation and the player's own guess of each wobble start (one per item; any
    number for a plain item). This is how a search program gets the rules to simulate with."""
    items = tuple(Item(i["kind"], i["cell"], i["value"], *(i["range"] or (None, None))) for i in obs["items"])
    room = Room(obs["floor"], obs["strip"], obs["robot"], items, tuple(guess), obs["size"], "a player's model",
                **{name: obs[name] for name in SETTINGS})
    return room, State(obs["tick"], obs["robot"], tuple(i["where"] for i in obs["items"]))


def legal(obs: dict, command) -> bool:
    """Whether a command may be given now. A fetch or grab needs the item still there and a free place in the bag."""
    if not isinstance(command, tuple) or not command:
        return False
    if command[0] == "home":
        return len(command) == 1
    if len(command) != 2:
        return False
    name, arg = command
    if name == "wait":
        return isinstance(arg, int) and arg >= 1
    if name == "go":
        return isinstance(arg, tuple) and arg in obs["floor"]
    if name in ("fetch", "grab") and isinstance(arg, int) and 0 <= arg < len(obs["items"]):
        item, free = obs["items"][arg], len(obs["in_bag"]) < obs["bag"]
        return free and item["where"] == THERE and (name == "fetch" or item["kind"] == FLASK)
    return False


def saved(room: Room, state: State) -> int:
    return sum(it.value for it, w in zip(room.items, state.where) if w == SAVED)


def settle(room: Room, state: State) -> State:
    """Flasks still on the bench when their wobble has ended are gone."""
    over = lambda k, w: w == THERE and room.hidden[k] is not None and room.hidden[k] + room.wobble <= state.tick
    return state._replace(where=tuple(GONE if over(k, w) else w for k, w in enumerate(state.where)))


def walk(room: Room, state: State, goal: tuple, steps: int) -> tuple:
    """(the tick the walk ends, the cell reached, whether the whole walk was made). It stops at the end of the run,
    and with cut_walk at the first cell reached at or after the start of a wobble that began during the walk."""
    t0 = state.tick
    made = min(steps, (room.end - t0) // room.step)  # cells walked before the run ends
    if room.cut_walk:
        began = [m for m, w in zip(room.hidden, state.where) if m is not None and w == THERE and m > t0]
        cut = -(-(min(began) - t0) // room.step) if began else made + 1  # the first cell reached once it wobbles
        if cut <= made:
            return t0 + cut * room.step, path(room.floor, state.cell, goal)[cut - 1], False
    if made == steps:
        return t0 + steps * room.step, goal, True
    return room.end, (path(room.floor, state.cell, goal)[made - 1] if made else state.cell), False


def step(room: Room, state: State, command: tuple) -> State:
    """The state when `command` ends. It does not check that the command is legal: play does."""
    name = command[0]
    if name == "wait":
        return settle(room, state._replace(tick=min(state.tick + command[1], room.end)))
    k = command[1] if name in ("fetch", "grab") else None
    goals = room.strip if name == "home" else (command[1],) if name == "go" else room.stands[k]
    steps, goal = nearest(room.floor, state.cell, goals)
    tick, cell, whole = walk(room, state, goal, steps)
    where = list(state.where)
    if whole and name == "home":
        where = [SAVED if w == BAG else WASTED if w == RUINED else w for w in where]
    elif whole and k is not None and room.items[k].kind == PLAIN:
        tick, where[k] = (tick + room.pick, BAG) if tick + room.pick <= room.end else (room.end, THERE)
    elif whole and k is not None and (name == "grab" or room.auto_grab):  # auto_grab off: a fetch only walks there
        began = room.hidden[k]
        last = began + room.wobble - room.grab  # the last tick a grab can start and still end inside the wobble
        if tick <= last:  # later than that: nothing happens, the command ends on arrival
            start = tick if name == "grab" or room.take_early else max(tick, began)  # "fetch" stands until it wobbles
            if start + room.grab <= room.end:
                tick, where[k] = start + room.grab, BAG if start >= began or room.take_early else RUINED
            else:
                tick = room.end
    return settle(room, State(tick, cell, tuple(where)))


def advance(room: Room, state: State, command: tuple) -> State:
    """step, with the rule that a command that changes nothing at all costs one tick."""
    after = step(room, state, command)
    return after if after != state else step(room, state, ("wait", 1))


def play(room: Room, player, unfair: bool = False) -> Game:
    """Play the room to the end with player(observation) -> a command, or None when it has nothing more to do.
    unfair=True shows the player the hidden moments (foresight, an upper reference only). It is the CALLER's word:
    nothing a player carries or says can switch it on."""
    state, done, caught = settle(room, State(0, room.start, (THERE,) * len(room.items))), [], 0
    while state.tick < room.end:
        obs = observe(room, state, unfair=unfair)
        command = player(obs)
        if command is None:
            break
        if not legal(obs, command):
            raise ValueError(f"illegal command {command!r} at tick {state.tick} in room {room.name}")
        after = advance(room, state, command)
        caught += sum(1 for k, it in enumerate(room.items) if it.kind == FLASK and state.where[k] == THERE
                      and after.where[k] == BAG and after.tick - room.grab >= room.hidden[k])
        done.append((state.tick, command, after.tick))
        state = after
    state = settle(room, state._replace(tick=room.end))
    return Game(saved(room, state) / room.total, caught, caught + state.where.count(GONE), done, state)
