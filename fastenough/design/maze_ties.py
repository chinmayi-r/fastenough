"""Every way the follower's ties can fall: what a careful player counts with under tie="random".

A player's copy of the rules (maze_grid.imagine) cannot know the room's draws. Asked for one outcome with `do`, it
settles each tie by a guess. A tie that falls the other way in the room can put the follower at the mouth of the
bay the robot has just walked into (the review of Dec 8, 2026 saw this once: 6 points lost). So the players do
not trust the guess for the command they are about to give:
    outcomes(s, command)   every state the command can end in, one for each way the ties can fall during it
    way_home(s)            the first command of a way to the strip that cannot fail, whichever way the ties fall
    holds(s, command)      True if the robot cannot be caught during the command and, under tie="random", a way
                           home that cannot fail is still there when it ends
With a fixed tie order (such as "NESW") the copy knows the follower exactly and there is one outcome.

Why `holds` asks for a way home and not only for "not caught": a player that starts on the strip and gives only
commands that hold, or the command of way_home, always has a way home that cannot fail. So under tie="random" it
is never caught, whatever the room draws. (A first version asked only for one walk on that is not caught. At
follower speed 5 that walk could end beside the follower with no time to leave: caught in rooms 0 and 1.)

The limits, so that none is silent. The way home is at most two walks: to a door, or to a junction and then to a
door (the same count as the simple rule's clock check, home="one_stop"). A player that needs three walks to get
round the follower is told there is no way. A command with more than MOST outcomes is counted as unsafe (see
outcomes). The door tie is one draw for a whole run, but a copy cannot remember which door the follower chose, so
both are tried every time. The end of the run counts as getting home: a walk it cuts short cannot be caught.
"""

from __future__ import annotations

from dataclasses import replace

from fastenough.design.maze_follower import Forks
from fastenough.design.maze_grid import do, over

MOST = 32  # outcomes of one command that are played; frozen on Dec 8, 2026, not tried at another value


def outcomes(s, command, check=True):
    """Every state `command` can end in from state s, as a list: one for each way the follower's ties (between
    equally short ways, and between two equally near doors) can fall while it runs. Under a fixed tie order: one.
    If there are more than MOST, the list ends with one state marked caught, so that a player who asks whether the
    command is safe in every outcome is told no."""
    if s.room.tie != "random":
        return [do(s, command, check)]
    ends, todo = [], [{}]
    while todo:
        if len(ends) + len(todo) > MOST:
            return ends + [s._replace(caught=True, bag=())]
        chosen = todo.pop()
        forks = Forks(chosen)
        end = do(s._replace(room=replace(s.room, seed=forks)), command, check)
        ends.append(end._replace(room=s.room))
        settled = dict(chosen)
        for number, of in forks.met.items():  # in the order the ties were met
            if number not in chosen:  # a tie met for the first time: each other option is one more line to play
                todo += [{**settled, number: other} for other in range(1, of)]
                settled[number] = 0
    return ends


def _sure_walk(s, cell):
    """The states a "go" to `cell` from s can end in, if in every one of them the robot got there (or the run ended
    first) and was neither caught nor blocked. None if any of them fails."""
    ends = outcomes(s, ("go", cell), False)
    fine = all(not end.caught and not end.blocked and (end.robot == cell or over(end)) for end in ends)
    return ends if fine else None


def way_home(s):
    """The first command of a way from s to the strip that cannot fail whichever way the ties fall, or None.
    It is ("go", door) if that walk is sure, or else ("go", junction) if that walk is sure and from every state
    it can end in some walk to a door is sure. Doors and junctions are tried nearest first."""
    maze = s.room.maze
    near = sorted((cell for cell in maze.nodes if cell != s.robot), key=lambda cell: maze.walk[s.robot][cell])
    for door in near:
        if door in maze.doors and _sure_walk(s, door):
            return ("go", door)
    for cell in near:
        ends = None if cell in maze.doors else _sure_walk(s, cell)
        if ends and all(over(end) or any(_sure_walk(end, door) for door in maze.doors) for end in ends):
            return ("go", cell)
    return None


def holds(s, command):
    """True if `command`, given in state s, cannot get the robot caught:
      1. in no outcome of the command is the robot caught while it runs, and
      2. under tie="random": in every outcome it ends with the run over, or on the strip, or where a way home
         that cannot fail is still there (way_home).
    Under a fixed tie order point 2 is not asked. There the copy is exact, and a plan that was made in it has
    already played its own way home."""
    careful, strip = s.room.tie == "random", s.room.maze.on_strip
    home_free = lambda end: over(end) or end.robot in strip or way_home(end) is not None
    return all(not end.caught and (not careful or home_free(end)) for end in outcomes(s, command))
