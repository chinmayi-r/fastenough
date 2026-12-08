"""Players of the follower in the maze that search. The rules are in maze_grid.py, thinking time in maze_thinking.py.

`plan` is a beam search over whole commands in `imagine(obs)`, the copy of the rules built from the observation
alone. It is NOT proven to find the best play: it keeps only the best `width` lines of play at every tick, ranked
by a hand-made guess (value on the strip, plus 0.75 of the value in the bag, plus a little for a follower that is
far away: the numbers of the attacker's script). So "best" here always means "best found". A wider beam finds
more and takes longer. WIDTH was set to 40 for speed on the laptop, not for strength.

What the search knows: the items on the floor and in the bag, the map, the follower's rule. It does not know the
calls to come. Only with foresight=True is it told them, which is UNFAIR and is kept as an upper reference.
Under tie="random" it cannot know the room's draws either; it plans with a stream of its own (see imagine).
"""

from __future__ import annotations

from collections import defaultdict

from fastenough.design.maze_grid import do, imagine, legal, on_floor, over
from fastenough.design.maze_players import fair_simple, gap, idle

WIDTH = 40  # lines of play kept at every tick


def plan(obs, width=WIDTH, calls=None):
    """The best line of play found from what is seen: a list of commands, empty if nothing can be gained.
    Lines of play are grouped by the tick they have reached, and tick by tick the best `width` of a group are
    played on by every command: fetch each item on the floor, go to each junction or door that can be reached
    without passing another, wait 10 ticks. Best is the most value on the strip, then the earliest tick.
    calls: UNFAIR, the calls to come as maze_grid.unfair_calls gives them; None for every fair player."""
    root = imagine(obs, calls)
    room, maze = root.room, root.room.maze
    home_and_back = lambda k: ((maze.walk[root.robot][room.items[k][0]] + min(maze.walk[room.items[k][0]][door]
                               for door in maze.doors)) * room.robot_ticks + room.pick_ticks)
    if not root.bag and not calls and all(root.t + home_and_back(k) > room.run_ticks for k in on_floor(root)):
        return []  # a straight count that leaves the follower out already shows no item can be home in time
    worth = lambda numbers: sum(room.items[k][1] for k in numbers)
    rank = lambda entry: worth(entry[0].home) + 0.75 * worth(entry[0].bag) + 0.02 * min(gap(entry[0]), 8)
    groups = defaultdict(dict)
    groups[root.t][root[2:]] = (root, None)
    best = (0, -root.t, None)  # (value on the strip, minus the tick, the line of play as a chain of commands)
    for tick in range(root.t, room.run_ticks):
        entries = list(groups.pop(tick, {}).values())
        if len(entries) > width:
            entries = sorted(entries, key=rank, reverse=True)[:width]
        for s, line in entries:
            if len(s.home) == len(room.items):
                continue  # every item this plan knows of is on the strip
            commands = [("fetch", k) for k in on_floor(s)] if len(s.bag) < room.bag else []
            commands += [("go", cell) for cell in maze.near[s.robot]] + [("wait", 10)]
            for command in commands:
                after = do(s, command, check=False)
                longer = (line, command)
                if (worth(after.home), -after.t) > best[:2]:
                    best = (worth(after.home), -after.t, longer)
                if not over(after):
                    groups[after.t].setdefault(after[2:], (after, longer))
    commands, line = [], best[2]
    while line:
        line, command = line
        commands.append(command)
    return commands[::-1]


def next_legal(line, obs):
    """Take commands off the front of `line` until one may be given now. Returns it, or None if the line is used up."""
    while line:
        command = line.pop(0)
        if legal(obs, command):
            return command
    return None


def search_player(obs, width=WIDTH, foresight=False, calls=None):
    """The search program: it plans again every time it is asked and gives the first command of the plan. With no
    plan worth following it does `idle` (waits on the strip, or goes home).
    foresight=True: UNFAIR. It must then be handed `calls`, the calls to come, by whoever runs the game."""
    if foresight and calls is None:
        raise ValueError("foresight needs the calls to come: pass calls=unfair_calls(state)")
    line = plan(obs, width, calls if foresight else None)
    return line[0] if line else idle(obs)


def _plan_once(width, then):
    memory = {}

    def player(obs):
        if "line" not in memory:
            memory["line"] = plan(obs, width)
        return next_legal(memory["line"], obs) or then(obs)

    return player


def plan_once_then_stand(width=WIDTH):
    """A fresh player that thinks at tick 0 only: it plans over what it sees then, follows the plan, and then
    stands where it is, 10 ticks at a time."""
    return _plan_once(width, lambda obs: ("wait", 10))


def plan_once_then_fair_simple(width=WIDTH):
    """A fresh player that plans at tick 0 over what it sees, follows the plan, and then plays fair_simple."""
    return _plan_once(width, fair_simple)
