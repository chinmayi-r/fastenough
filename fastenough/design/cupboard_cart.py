"""The bridge from the hidden cupboards to the maze task's cart code, so that no cart rule is written twice.

A moment of the cupboard game can be written as a state of the maze task (cupboard_grid.mirror): the cupboards are
its items, and "fetch k" there is "walk to cupboard k and stand". Every count below is made by the maze task's own
functions on that state: its "safe now" check (maze_players.safe_now), its ways home, and its count over every way
the cart's ties can fall (maze_ties). With no cart in the room (clock="short_run") the same functions are used;
"safe now" is then only a count of the clock: there is time to walk there, stand, and walk to a door.

The numbers, FROZEN with the maze task's on Dec 8, 2026: MARGIN = 2 cells (maze_players.MARGIN), and the clock
check "one_stop" (home by one walk to a door, or by one walk to a junction and one more to a door).
"""

from __future__ import annotations

from fastenough.design import maze_grid, maze_players, maze_ties
from fastenough.design.cupboard_grid import imagine, mirror

MARGIN, HOME = maze_players.MARGIN, "one_stop"


def as_maze(s, command):
    """`command` given in state s, as (state, command) of the maze task."""
    kind, arg = command
    if kind in ("open", "take"):
        return mirror(s, s.room.open_ticks if kind == "open" else s.room.pick_ticks), ("fetch", arg)
    return mirror(s), (command if kind == "wait" else ("go", arg))


def from_maze(s, command):
    """A walk or a wait of the maze task as a command of this game: a "go" to a door is "home" by that door."""
    return ("home", command[1]) if command[0] == "go" and command[1] in s.room.maze.doors else command


def outcomes(s, command):
    """Every maze-task state `command` can end in, one for each way the cart's ties can fall (maze_ties.outcomes)."""
    return maze_ties.outcomes(*as_maze(s, command))


def holds(s, command):
    """True if `command` cannot get the robot caught, whichever way the cart's ties fall, and under tie="random"
    a way home that cannot fail is still there when it ends (maze_ties.holds)."""
    return maze_ties.holds(*as_maze(s, command))


def stand_for(s, k):
    """The ticks the robot must stand at cupboard k to have its item: open and pick, or only pick if it is open."""
    return s.room.pick_ticks + (s.room.open_ticks if s.seen[k] is None else 0)


def safe_now(s, k):
    """The maze task's "safe now" check for one trip to cupboard k, counted as if the item is there: the robot
    can walk to k, open it (if closed) and pick, is then not shut in by the cart (MARGIN cells), and can be home
    by the last tick. It counts the full pick: a cupboard is opened only if there is time to take what is in it."""
    return maze_players.safe_now(mirror(s, stand_for(s, k)), k, MARGIN, HOME)


def safe_by_door(s, k):
    """For a robot on the strip: a door from which the trip to cupboard k is safe now, whichever way the ties fall
    on the walk to that door. None: no such door. (The maze task's fair rule counts from both doors in this way.)"""
    start = mirror(s, stand_for(s, k))
    for door in s.room.maze.doors:
        if door != s.robot:
            ends = maze_ties.outcomes(start, ("go", door))
            if all(maze_players.reached(end, door) and not maze_grid.over(end)
                   and maze_players.safe_now(end, k, MARGIN, HOME) for end in ends):
                return door
    return None


def way_out(s):
    """Go home by the nearest door the robot can reach by the last tick without meeting the cart; if there is
    none, go where the cart is farthest away (maze_players.home_command, flee_command)."""
    spot = mirror(s)
    return from_maze(s, maze_players.home_command(spot) or maze_players.flee_command(spot))


def far_door(s):
    """The door whose aisle cell in front is farthest from the cart (maze_players.far_door)."""
    return maze_players.far_door(mirror(s))


def fall_back(obs):
    """What a player does when it has no plan (as maze_search.fall_back): on the strip wait 2 ticks. Elsewhere,
    under tie="random", start the way home that cannot fail (maze_ties.way_home) if there is one; else `way_out`."""
    s = imagine(obs)
    if s.robot in s.room.maze.on_strip:
        return ("wait", 2)
    sure = maze_ties.way_home(mirror(s)) if s.room.tie == "random" else None
    return from_maze(s, sure) if sure else way_out(s)
