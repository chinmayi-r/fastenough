"""Players of the follower in the maze that never search. The rules are in maze_grid.py.

THE SIMPLE RULE for the three conditions (random must do badly; the simple rule must do clearly worse than a
player with unlimited time; the simple rule must not be near the top) is `fair_simple`. Named by the review of
Dec 8, 2026, to be confirmed. What it counts, in plain words:
    For every item on the floor, most valuable first, it plays one fetch in its copy of the rules and asks:
    is the item then in my bag before the last tick; can I walk on from there to some junction or door and arrive
    with the follower still 2 cells away (or be on the strip); and can I be home by the last tick, by one walk to a
    door or by one walk to a junction and one more to a door, without meeting the follower? It fetches the first
    item that passes. Standing on the strip it asks the same from each other door, and walks to that door. With
    nothing that passes it goes home by a door it can reach, or else to the junction or door that leaves the
    follower farthest away. On the strip with nothing that passes it walks to the door farther from the follower.
It never looks past one fetch and it counts no call to come. Every count is made by playing commands in
`imagine(obs)`, a copy of the rules built from the observation alone. That is a search one command deep (the
attack's finding 2 says so): about 40 played commands for one item, which no person could do without counting.

<<< A CONDITION CHOSEN BY THE BUILDER, NOT BY THE OWNER >>> The clock check of fair_simple is home="one_stop" (see
safe_now). The builder chose it after seeing the design's example room, where the stricter check, home="direct",
scored 6 of 13 and "one_stop" scored 11 of 13 under the author's conventions. No generated room had been played
then. The choice makes the simple rule stronger, so a gap above it is harder to show. `fair_simple_direct_home`
is the stricter, earlier version, kept for comparison only.

Under tie="random" every count is made for every way the follower's ties can fall (maze_ties.outcomes), and a
fetch, a way home or a flight counts only if it passes in all of them. Under a fixed tie order nothing changes.

Every number in this file, FROZEN on Dec 8, 2026. None may be changed after a measured room has been played:
    MARGIN = 2          cells the follower must still be away when the robot is clear after a fetch (the design's)
    FLEE_FAR = 6        when fleeing, a follower this many cells away counts as far enough (the author's script)
    home = "one_stop"   the clock check of fair_simple and nearest_safe: at most one junction on the way to a door
    wait 10 ticks       on the strip when no item is on the floor (fair rules, built_simple, random_play)
    wait 4 ticks        at the door farther from the follower, when items lie on the floor and none passes
    wait 2 ticks        when every walk can meet the follower, and in `idle` on the strip
    99                  what `gap` and `far_door` say for "no way", and `gap` for a robot on the strip
The waits are in ticks and do not grow with a room's time_scale. `fair_rule(margin=...)` gives the fair rule with
another margin for the report's --margin switch; fair_simple itself always uses MARGIN.

Other players here: built_simple (the dataset's old simple rule), nearest_safe, and random_play(seed), which gives
a fresh player for one run since it keeps its own stream of chance. The design author's and the attacker's rules,
replayed as their scripts played them, are in maze_replayed.py. A short rule written for a cart at 5 ticks a cell,
`fast_cart_rule`, is in maze_fast_cart.py (the second review of Dec 8, 2026, "must fix" 9). It is not the simple
rule, and no rule or number in this file was changed for it.
"""

from __future__ import annotations

import random

from fastenough.design.maze_grid import imagine, on_floor, over
from fastenough.design.maze_ties import outcomes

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
    It looks no further than this one fetch, and it counts no call to come: the copy of the rules holds none.
    Under tie="random" each of the walks above must pass whichever way the follower's ties fall during it."""
    return all(_safe_after(after, k, margin, home) for after in outcomes(s, ("fetch", k)))


def _safe_after(after, k, margin, home):
    """Points 1 to 3 of safe_now for one state `after` in which the fetch of item k can end."""
    if k not in after.bag or over(after):
        return False
    maze = after.room.maze
    stops = [(cell, [after] if cell == after.robot else outcomes(after, ("go", cell))) for cell in maze.nodes]
    arrives = lambda cell, ends: all(reached(stop, cell) for stop in ends)
    if not any(arrives(cell, ends) and all(gap(stop) >= margin for stop in ends) for cell, ends in stops):
        return False
    if home is None:
        return True
    onward = lambda stop: home == "one_stop" and not over(stop) and home_command(stop) is not None
    return any(arrives(cell, ends) and (cell in maze.doors or all(onward(stop) for stop in ends))
               for cell, ends in stops)


def home_command(s):
    """Go to the nearest door the robot can reach by the last tick without meeting the follower, whichever way the
    ties fall. None: no such door."""
    maze = s.room.maze
    doors = [(maze.walk[s.robot][door], door) for door in maze.doors
             if door != s.robot and all(reached(there, door) for there in outcomes(s, ("go", door)))]
    return ("go", min(doors)[1]) if doors else None


def flee_command(s):
    """Go to the junction or door that leaves the follower farthest away on arrival (FLEE_FAR cells count as far
    enough), the nearer one on a tie. Under tie="random" the nearest the follower can be on arrival is what counts.
    If every walk can meet the follower: wait 2 ticks."""
    maze, best = s.room.maze, None
    for cell in maze.nodes:
        ends = [] if cell == s.robot else outcomes(s, ("go", cell))
        if ends and not any(there.caught or there.blocked for there in ends):
            key = (min(min(gap(there), FLEE_FAR) for there in ends), -maze.walk[s.robot][cell])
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
    other door, and the command is then "go to that door" (under tie="random": usable whichever way the ties fall
    on the walk to that door)."""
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
                ends = [] if door == s.robot else outcomes(s, ("go", door))
                if ends and all(reached(there, door) and not over(there) and usable(there, k) for there in ends):
                    options.append((rank(maze.walk[s.robot][door] + maze.walk[door][cell]), ("go", door), value))
    return options


def on_strip_with_nothing(s):
    """On the strip with nothing to fetch: wait if the floor is empty, else walk to the door farther from the follower."""
    if not on_floor(s):
        return ("wait", 10)
    door = far_door(s)
    return ("go", door) if door != s.robot else ("wait", 4)


def _fair(obs, nearest=False, home="one_stop", margin=MARGIN):
    s = imagine(obs)
    options = fetch_options(s, lambda state, k: safe_now(state, k, margin, home), nearest, two_doors=True)
    if options:
        return min(options)[1]
    if s.robot in s.room.maze.on_strip:
        return on_strip_with_nothing(s)
    return home_command(s) or flee_command(s)


def fair_rule(margin=MARGIN, nearest=False, home="one_stop"):
    """The fair rule with a margin of `margin` cells, as a player. fair_rule() is fair_simple. For the report's
    --margin switch (the attack asks for margins 1, 2 and 3 to be measured); the frozen rules below do not use it."""
    return lambda obs: _fair(obs, nearest, home, margin)


def fair_simple(obs):
    """THE simple rule: the design's part 4 with the attack's change 4. No settings; the margin is 2 cells.
    "Fetch the most valuable item that is safe now. If the bag is full or nothing is safe, go home by a door I can
    reach. On the strip with nothing safe, walk to the door farther from the follower." Safe now is safe_now with
    the clock check home="one_stop". On the strip every fetch is counted from each other door as well, and the
    command is then to walk to that door."""
    return _fair(obs)


def fair_simple_direct_home(obs):
    """fair_simple with the attacker's stricter clock check, home="direct". Kept beside it for comparison: after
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
    junction or door, wait 10 ticks. Its chance comes from a stream of its own, named "maze random play" and the
    seed: apart from the stream that makes room number `seed` and from the stream that settles the room's ties."""
    rng = random.Random(f"maze random play {seed}")

    def player(obs):
        options = [("fetch", k) for k in sorted(obs["items"])] if len(obs["bag"]) < obs["bag_size"] else []
        options += [("go", cell) for cell in obs["junctions"] + obs["doors"] if cell != obs["robot"]]
        return rng.choice(options + [("wait", 10)])

    return player
