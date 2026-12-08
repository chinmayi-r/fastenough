"""Players of "people walking through the room" that never search. The rules are in people_grid.py.

THE SIMPLE RULE for CR's three conditions (random must do badly; the simple rule must do clearly worse than a
player with unlimited time; the simple rule must not be near the top) is `fair_simple`: the paper's fair simple
rule, doc_ideas_B.md, idea 5, part 4. Named so by the builder on Dec 8, 2026, as the build brief asks, for CR to
confirm. In the paper's words:
    "Fetch the most valuable item that is clear now. Bag full or nothing clear: go home by a door that is clear.
    On the strip with nothing clear: wait a second and look again. Start no fetch that cannot be home by second 50."
"Clear now" is the paper's straight count, one fetch ahead (`clear_fetch`): the walk there, the pick and the walk
home by one door meet nobody, counted three times: with every pick length that is not shown at its least, at its
middle and at its most (2, 4 and 6 seconds for a pick not begun). The count is made by playing the two commands
in three copies of the rules built from the observation alone (people_view.imagine). It knows the people, reads
their lists, and looks no further than one fetch.

`short_rule` is the paper's best short rule, same part:
    "1. Among the items that are clear now, take the one with the most value per second of walking and picking.
    2. Bag full or nothing clear: home. 3. On the strip with nothing clear: walk along the strip to the door
    nearest the most valuable item left, and wait there."

What the paper's sentences leave open is played as the paper helper's script played it (calc_docB/e5.py, rule_cmd):
    - Among equally valuable clear items the one with the shorter fetch is taken (ticks of walk and pick in the
      middle count, built-in waits included), then the lower number. The short rule's "per second" divides by the
      same ticks.
    - "Home by a door that is clear": the nearer door first. In the aisles with no clear door: wait a second if
      standing here is clear in all three counts, else walk to the nearer door all the same (`way_out`).
    - A fetch is clear only if one and the same door is clear after it in all three counts, nearer door first.
One thing is NOT as the script, decided from the paper's sentence before anything was played: each of the three
counts here plays the fetch and then the way home by its own clock. The script started the way home of all three
counts at the tick the fetch ends in the middle count. That misses a person who, in the longest count, has walked
into the robot's bay by then, and it counts a person the robot has, in the shortest count, already left behind.
`script_simple` and `script_short` are the two rules with the script's count, kept for comparison only: on the
paper's example room, under the paper's conventions, they replay the paper's two hand lines tick for tick.

Every number in this file, FROZEN on Dec 8, 2026, before any generated room was played:
    WAIT = 10      ticks of every wait these players give: the paper's "wait 1 s"
    three counts   "mid", "lo", "hi" of people_view.imagine

Other players here: built_simple (the dataset's old simple rule, which does not look at people),
random_play(seed), which gives a fresh player for one run since it keeps its own stream of chance, and
stand_still, a robot that never moves (added Dec 8, 2026 after the review, as the floor to read random play by).
"""

from __future__ import annotations

import random

from fastenough.design.people_grid import do, on_floor
from fastenough.design.people_view import imagine

WAIT = 10


def three_counts(obs):
    """Three copies of the rules built from what is seen: every pick length that is not shown at its middle, at
    its least and at its most. The middle one comes first."""
    return [imagine(obs, guess) for guess in ("mid", "lo", "hi")]


def quiet(states, command):
    """Play `command` in every state. The states after it, or None if it meets a person in any of them."""
    after = [do(s, command, check=False) for s in states]
    return None if any(b.contacts > a.contacts for a, b in zip(states, after)) else after


def clear_fetch(states, k, clock="own"):
    """The paper's "clear now" for item k, counted in `states` (three_counts): in every count the fetch meets
    nobody and ends with the item in the bag, and then one and the same door, the nearer one first, is reached by
    the last tick without meeting anybody. Returns the ticks the fetch takes in the first count, or None.
    clock="middle": the script's count. The way home of every count starts at the first count's tick."""
    room, maze = states[0].room, states[0].room.maze
    picked = quiet(states, ("fetch", k))
    if picked is None or any(k not in s.bag for s in picked):
        return None
    if clock == "middle":
        picked = [picked[0]._replace(room=s.room) for s in picked]
    for door in sorted(maze.doors, key=lambda door: maze.walk[room.items[k][0]][door]):
        back = quiet(picked, ("home", door))
        if back and all(s.robot == door for s in back):
            return picked[0].t - states[0].t
    return None


def way_out(states):
    """What a rule does in the aisles when it fetches nothing: home by the nearer door that is clear in every
    count. No door clear: wait if standing here is clear in every count, else walk to the nearer door anyway."""
    s = states[0]
    doors = sorted(s.room.maze.doors, key=lambda door: s.room.maze.walk[s.robot][door])
    for door in doors:
        back = quiet(states, ("home", door))
        if back and all(b.robot == door for b in back):
            return ("home", door)
    return ("wait", WAIT) if quiet(states, ("wait", WAIT)) else ("home", doors[0])


def idle(obs):
    """What a player does when it has no plan: on the strip wait a second, elsewhere `way_out`."""
    states = three_counts(obs)
    return ("wait", WAIT) if states[0].robot in states[0].room.maze.on_strip else way_out(states)


def _rule(obs, per_second, to_door, clock="own"):
    states = three_counts(obs)
    s = states[0]
    room, maze = s.room, s.room.maze
    if len(s.bag) < room.bag:
        options = []
        for k in on_floor(s):
            ticks, value = clear_fetch(states, k, clock), room.items[k][1]
            if ticks is not None:
                options.append(((-value / ticks, 0) if per_second else (-value, ticks), k))
        if options:
            return ("fetch", min(options)[1])
    if s.robot not in maze.on_strip:
        return way_out(states)
    left = on_floor(s)
    if to_door and left:  # the short rule's line 3
        dearest = max(left, key=lambda k: (room.items[k][1], -k))
        door = min(maze.doors, key=lambda door: maze.walk[door][room.items[dearest][0]])
        if door != s.robot:
            return ("home", door)
    return ("wait", WAIT)


def fair_simple(obs):
    """THE simple rule: the paper's fair simple rule, as quoted at the top of this file. No settings."""
    return _rule(obs, per_second=False, to_door=False)


def short_rule(obs):
    """The paper's best short rule, as quoted at the top of this file: most value per second of walking and
    picking among the clear items; on the strip with nothing clear it walks to the door nearest the most valuable
    item left (the lower number among equally valuable ones, the upper door among equally near ones)."""
    return _rule(obs, per_second=True, to_door=True)


def script_simple(obs):
    """For comparison only, NOT the simple rule: fair_simple with the paper helper's script's count (clock="middle")."""
    return _rule(obs, per_second=False, to_door=False, clock="middle")


def script_short(obs):
    """For comparison only: short_rule with the paper helper's script's count (clock="middle")."""
    return _rule(obs, per_second=True, to_door=True, clock="middle")


def built_simple(obs):
    """The dataset's old simple rule, as maze_players.built_simple: with anything in the bag go to the nearest
    door; else fetch the most valuable item on the floor, the nearer one on a tie. It does not look at people.
    (The paper's 0.35 was another reading: its fair rule with the people left out, which fills the bag first.)"""
    s = imagine(obs)
    maze, floor = s.room.maze, on_floor(s)
    if s.bag:
        return ("home", min(maze.doors, key=lambda door: maze.walk[s.robot][door]))
    if floor:
        return ("fetch", max(floor, key=lambda k: (s.room.items[k][1], -maze.walk[s.robot][s.room.items[k][0]], -k)))
    return ("wait", WAIT)


def stand_still(obs):
    """A robot that never moves: one wait to the end of the run, on the strip cell where every room starts it.
    It brings nothing home and meets nobody, so it scores 0: the floor of the scale."""
    return ("wait", obs["run_ticks"] - obs["tick"])


def random_play(seed):
    """A fresh player that picks by chance among every command of the paper's page that is legal: fetch any item
    on the floor (if the bag has room), home by either door, go to any ring corner (never its own cell), wait a
    second. Its chance comes from a stream of its own, named "people random play" and the seed: apart from the
    streams that make room number `seed` and its people."""
    rng = random.Random(f"people random play {seed}")

    def player(obs):
        options = [("fetch", k) for k in sorted(obs["items"])] if len(obs["bag"]) < obs["bag_size"] else []
        options += [("home", door) for door in obs["doors"] if door != obs["robot"]]
        options += [("go", corner) for corner in obs["corners"] if corner != obs["robot"]]
        return rng.choice(options + [("wait", WAIT)])

    return player
