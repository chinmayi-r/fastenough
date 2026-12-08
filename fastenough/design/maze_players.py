"""Players of the follower in the maze that never search. The rules are in maze_grid.py.

A player is a function from an observation to one command: built_simple, fair_simple, fair_simple_direct_home,
nearest_safe. random_play(seed) gives a fresh player for one run, since it keeps its own stream of chance.
The design author's and the attacker's rules, replayed as their scripts played them, are in maze_replayed.py.

Every count is made by playing commands in `imagine(obs)`, a copy of the rules built from the observation alone.
That is a search one command deep (the attack's finding 2 says so): a person could not do it without counting.

Decided by the builder, for CR to review: fair_simple's clock check is home="one_stop" (see safe_now). The
attacker's own check, home="direct", was seen beside it on the design's example room only, before any generated
room was played: 6 of 13 against 11 of 13 under the author's conventions. Both rules are kept.

Numbers fixed here. None was tried at another value on any room of maze_rooms.make_room:
    MARGIN = 2      cells the follower must still be away when the robot is clear after a fetch (the design's)
    FLEE_FAR = 6    when fleeing, a follower this many cells away counts as far enough (the author's script)
    waits           10 ticks on the strip when no item is on the floor, 4 at the far door, 2 when nothing else is left
"""

from __future__ import annotations

import random

from fastenough.design.maze_grid import do, imagine, on_floor, over

MARGIN, FLEE_FAR = 2, 6


def gap(s):
    """Cells the follower has to walk to reach the robot. 99 when the robot is on the strip or there is no way."""
    maze = s.room.maze
    return 99 if s.robot in maze.on_strip else maze.roll.get(s.follower, {}).get(s.robot, 99)


def reached(s, cell):
    """True if a walk ended on `cell`: not caught, not blocked, not cut off by the end of the run."""
    return s.robot == cell and not s.caught and not s.blocked


def safe_now(s, k, margin=MARGIN, home=None):
    """The shared "safe now" count, one fetch ahead. It plays "fetch item k" from state s in the copy of the rules
    and says yes only if all of this holds:
      1. the fetch ends with the item in the bag before the last tick: not caught, not blocked, not out of time;
      2. from the item's cell there is at least one junction or door that the robot can then walk to without being
         caught or blocked, where on arrival it is on the strip or the follower still has at least `margin` cells
         to walk to it;
      3. only if `home` is given, a clock check that counts the follower's moves (the attack's change 4):
         home="direct": from the item's cell one "go" to a door gets the robot onto the strip by the last tick
                        without being caught or blocked (the attacker's own check, home_ok in its script);
         home="one_stop": the same, or the robot gets there by one "go" to a junction and then one "go" to a door.
    It looks no further than this one fetch, and it counts no call to come: the copy of the rules holds none."""
    after = do(s, ("fetch", k))
    if k not in after.bag or over(after):
        return False
    maze = s.room.maze
    stops = [(cell, after if cell == after.robot else do(after, ("go", cell))) for cell in maze.nodes]
    if not any(reached(stop, cell) and gap(stop) >= margin for cell, stop in stops):
        return False
    if home is None:
        return True
    onward = lambda stop: home == "one_stop" and not over(stop) and home_command(stop) is not None
    return any(reached(stop, cell) and (cell in maze.front or onward(stop)) for cell, stop in stops)


def home_command(s):
    """Go to the nearest door the robot can reach by the last tick without meeting the follower. None: no such door."""
    maze = s.room.maze
    doors = [(maze.walk[s.robot][door], door) for door in maze.doors
             if door != s.robot and reached(do(s, ("go", door)), door)]
    return ("go", min(doors)[1]) if doors else None


def flee_command(s):
    """Go to the junction or door that leaves the follower farthest away on arrival (FLEE_FAR cells count as far
    enough), the nearer one on a tie. If every walk meets the follower: wait 2 ticks."""
    maze, best = s.room.maze, None
    for cell in maze.nodes:
        there = None if cell == s.robot else do(s, ("go", cell))
        if there is not None and not there.caught and not there.blocked:
            key = (min(gap(there), FLEE_FAR), -maze.walk[s.robot][cell])
            if best is None or key > best[0]:
                best = (key, cell)
    return ("go", best[1]) if best else ("wait", 2)


def far_door(s):
    """The door whose aisle cell in front is farthest from the follower; the lower one on the drawing on a tie."""
    maze = s.room.maze
    return max((maze.roll.get(s.follower, {}).get(maze.front[door], 99), door) for door in maze.doors)[1]


def idle(obs):
    """What a player does when it has no plan: on the strip wait 2 ticks, elsewhere go home, or flee if it cannot."""
    s = imagine(obs)
    return ("wait", 2) if s.robot in s.room.maze.on_strip else home_command(s) or flee_command(s)


def fetch_options(s, usable, nearest=False, two_doors=False):
    """The fetches a rule may start now, as [(rank, command, value)]; the smallest is the rule's choice.
    `usable(state, k)` is the rule's own test of one fetch. Rank: most valuable first (nearest=True: nearest
    first), then the shorter walk. two_doors: on the strip a fetch that is not usable from here is tried from each
    other door, and the command is then "go to that door"."""
    room, maze, options = s.room, s.room.maze, []
    if len(s.bag) >= room.bag:
        return options
    for k in on_floor(s):
        cell, value = room.items[k][:2]
        rank = lambda steps: (steps, -value) if nearest else (-value, steps)
        if usable(s, k):
            options.append((rank(maze.walk[s.robot][cell]), ("fetch", k), value))
        elif two_doors and s.robot in maze.on_strip:
            for door in maze.doors:
                there = None if door == s.robot else do(s, ("go", door))
                if there is not None and reached(there, door) and not over(there) and usable(there, k):
                    options.append((rank(maze.walk[s.robot][door] + maze.walk[door][cell]), ("go", door), value))
    return options


def on_strip_with_nothing(s):
    """On the strip with nothing to fetch: wait if the floor is empty, else walk to the door farther from the follower."""
    if not on_floor(s):
        return ("wait", 10)
    door = far_door(s)
    return ("go", door) if door != s.robot else ("wait", 4)


def _fair(obs, nearest=False, home="one_stop"):
    s = imagine(obs)
    options = fetch_options(s, lambda state, k: safe_now(state, k, MARGIN, home), nearest, two_doors=True)
    if options:
        return min(options)[1]
    if s.robot in s.room.maze.on_strip:
        return on_strip_with_nothing(s)
    return home_command(s) or flee_command(s)


def fair_simple(obs):
    """The fair simple rule: the design's part 4 with the attack's change 4. No settings; the margin is 2 cells.
    "Fetch the most valuable item that is safe now. If the bag is full or nothing is safe, go home by a door I can
    reach. On the strip with nothing safe, walk to the door farther from the follower." Safe now is safe_now with
    the clock check home="one_stop". On the strip every fetch is counted from each other door as well, and the
    command is then to walk to that door."""
    return _fair(obs)


def fair_simple_direct_home(obs):
    """fair_simple with the attacker's stricter clock check, home="direct". Kept beside it for CR to compare: after
    most fetches the follower stands on the direct way home, so this rule refuses fetches that have a way round."""
    return _fair(obs, home="direct")


def nearest_safe(obs):
    """As fair_simple, but the nearest safe item first in place of the most valuable."""
    return _fair(obs, nearest=True)


def built_simple(obs):
    """The dataset's existing simple rule: with anything in the bag go to the nearest door; else fetch the most
    valuable item on the floor, the nearer one on a tie. It does not look at the follower."""
    s = imagine(obs)
    maze, floor = s.room.maze, on_floor(s)
    if s.bag:
        return ("go", min(maze.doors, key=lambda door: maze.walk[s.robot][door]))
    if floor:
        return ("fetch", max(floor, key=lambda k: (s.room.items[k][1], -maze.walk[s.robot][s.room.items[k][0]], -k)))
    return ("wait", 10)


def random_play(seed):
    """A fresh player that picks by chance among: fetch any item on the floor (if the bag has room), go to any
    junction or door, wait 10 ticks. Its chance comes from random.Random(seed)."""
    rng = random.Random(seed)

    def player(obs):
        options = [("fetch", k) for k in sorted(obs["items"])] if len(obs["bag"]) < obs["bag_size"] else []
        options += [("go", cell) for cell in obs["junctions"] + obs["doors"] if cell != obs["robot"]]
        return rng.choice(options + [("wait", 10)])

    return player
