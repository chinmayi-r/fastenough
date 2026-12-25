"""Players of the hidden cupboards that never search. The rules are in cupboard_grid.py.

THE SIMPLE RULE for the three conditions (random must do badly; the simple rule must do clearly worse than a
player with unlimited time; the simple rule must not be near the top) is `fair_simple`. Named by the builder on
Dec 8, 2026, from the paper's "fair simple rule", to be confirmed. In plain words:
    1. If the cupboard I stand at is open with its item inside, my bag has room and it is safe now: take it.
    2. Else count each closed cupboard as its listed value times its chance of being full (cupboard_belief.py,
       worked out again after every look), and each opened cupboard whose item is still inside as its value.
       Go for the one that counts most and is safe now: open it, or take it if it is open.
    3. With a full bag, or nothing safe now: go home by a door I can reach. On the strip: wait.
`short_rule` is the paper's best short rule: the same, but in step 2 it goes for the most count per tick of
walking, opening and picking. `built_simple` is the dataset's old simple rule, for information only.

"Safe now" is the maze task's check, for both rules and both clocks (cupboard_cart.safe_now): the trip to the
cupboard, the opening and the pick end before the cart can shut the robot in, and a door can be reached by the
last tick. With no cart it is only that clock count. With the cart the rules also do what the maze task's fair
rule does on the strip: a cupboard that is not safe from here is counted from the other door, and with nothing
safe the robot walks to the door farther from the cart.

<<< TWO CHOICES OF THE BUILDER, NOT OF THE OWNER, both made before any generated room was played >>>
  - "Time is short" counts the FULL pick. The paper helper's script (calc_docB/e12.py, `rule`) counted the pick at
    its expected length (chance times pick) and then took whatever it found, which can leave the robot in a bay
    with a full bag and no time to walk home. Counting the full pick cannot do that. It makes both rules stronger,
    not weaker. With it the paper's two hand-played lines on the example room come out tick for tick (test).
  - With the cart, `short_rule` gets the same "safe now" check as the simple rule. The paper played it with no cart.

Every number in this file, FROZEN on Dec 8, 2026. None may be changed after a measured room has been played:
    wait 10 ticks       on the strip with nothing left worth a trip (the fair rules, built_simple, random_play)
    wait 4 ticks        at the door farther from the cart, when a cupboard is left and none is safe now
    MARGIN = 2 cells and the clock check "one_stop": the maze task's, see cupboard_cart.py
Ties in step 2: the fewer ticks of walking, opening and picking first, then the lower cupboard number.
"""

from __future__ import annotations

import random

from fastenough.design.cupboard_belief import full_chances
from fastenough.design.cupboard_cart import far_door, safe_by_door, safe_now, way_out
from fastenough.design.cupboard_grid import closed, imagine, inside


def trips(obs):
    """Every trip that can still gain something, as [(count, ticks, kind, k)].
    A closed cupboard: count = listed value times its chance of being full; ticks = the walk, the opening, and
    the pick times that chance (the paper's "seconds of walking, opening and picking"); kind "open".
    An opened cupboard whose item is still inside: count = its value; ticks = the walk and the pick; kind "take"."""
    chance, rules, out = full_chances(obs), obs["rules"], []
    steps = imagine(obs).room.maze.walk[obs["robot"]]
    for k, (cell, value) in obs["list"].items():
        walk = steps[cell] * rules["robot_ticks"]
        if k in chance:
            out.append((value * chance[k], walk + rules["open_ticks"] + chance[k] * rules["pick_ticks"], "open", k))
        elif k in obs["inside"]:
            out.append((value, walk + rules["pick_ticks"], "take", k))
    return out


def _fair(obs, per_tick):
    s = imagine(obs)
    room, maze = s.room, s.room.maze
    on_strip, cart = s.robot in maze.on_strip, s.follower is not None
    order = (lambda trip: (-trip[0] / trip[1], trip[3])) if per_tick else (lambda trip: (-trip[0], trip[1], trip[3]))
    ranked = sorted(trips(obs), key=order)
    if len(s.bag) < room.bag:
        here = [k for k in inside(s) if room.cupboards[k][0] == s.robot]
        if here and safe_now(s, here[0]):
            return ("take", here[0])  # step 1: take what you find
        for _, _, kind, k in ranked:  # step 2: the trip that counts most and is safe now
            if safe_now(s, k):
                return (kind, k)
            door = safe_by_door(s, k) if on_strip and cart else None
            if door:
                return ("home", door)  # it is safe from the other door: walk there along the strip
    if not on_strip:
        return way_out(s)  # step 3: home by a door I can reach (with the cart in the way: away from it)
    if not (ranked and cart):
        return ("wait", 10)
    door = far_door(s)
    return ("home", door) if door != s.robot else ("wait", 4)


def fair_simple(obs):
    """THE simple rule: the paper's fair simple rule (doc_ideas_B.md, idea 12, part 2). No settings.
    "Count each closed cupboard as its listed value times its chance of being full. Open the one that counts most.
    Take what you find. Home when the bag is full or time is short." It works the chances out again after each
    look. A trip is made only if it is safe now, which with the cart is the maze task's check."""
    return _fair(obs, per_tick=False)


def short_rule(obs):
    """The paper's best short rule: as fair_simple, "but choosing the most expected value per second of walking,
    opening and picking". Not the simple rule: it is the best short rule the paper found, for the test that a
    short rule must stay below the search."""
    return _fair(obs, per_tick=True)


def built_simple(obs):
    """The dataset's old simple rule, for information: it believes the list and does not look at the cart, the
    clock or the chances. With anything in the bag it goes home by the nearest door. Else, if the cupboard it
    stands at is open with its item inside, it takes it. Else it goes for the most valuable listed item that may
    still be there (a closed cupboard: open it; an open one with its item inside: take it), the nearer one on a
    tie, then the lower number. With nothing left it waits 10 ticks."""
    s = imagine(obs)
    room, maze = s.room, s.room.maze
    if s.bag:
        return ("home", min(maze.doors, key=lambda door: maze.walk[s.robot][door]))
    here = [k for k in inside(s) if room.cupboards[k][0] == s.robot]
    if here:
        return ("take", here[0])
    best = lambda k: (room.cupboards[k][1], -maze.walk[s.robot][room.cupboards[k][0]], -k)
    left = [("open", k) for k in closed(s)] + [("take", k) for k in inside(s)]
    return max(left, key=lambda command: best(command[1])) if left else ("wait", 10)


def options(obs):
    """Every kind of command that may be given now: open each closed cupboard, take from each opened cupboard
    whose item is inside (if the bag has room), go home by each door, go to each junction, wait 10 ticks."""
    out = [("open", k) for k in obs["list"] if k not in obs["opened"]]
    if len(obs["bag"]) < obs["bag_size"]:
        out += [("take", k) for k in obs["inside"]]
    out += [("home", door) for door in obs["doors"] if door != obs["robot"]]
    return out + [("go", cell) for cell in obs["junctions"] if cell != obs["robot"]] + [("wait", 10)]


def random_play(seed):
    """A fresh player that picks by chance, evenly, among `options`. Its chance comes from a stream of its own,
    named "cupboard random play" and the seed: apart from the streams that make room number `seed`, fill its
    cupboards and settle its ties."""
    rng = random.Random(f"cupboard random play {seed}")
    return lambda obs: rng.choice(options(obs))
