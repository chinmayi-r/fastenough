"""The design author's and the attacker's short rules for the follower in the maze, replayed as their throwaway
scripts played them (results/tasks_dec08/calc_round2 and calc_attack_round2). They are kept to reproduce the two
documents' numbers on the example room and to be measured beside the fixed players of maze_players.py.

author_simple is used as it is. lure_rule() and four_line_rule() give a fresh player for one run, since each
remembers something between commands.

SPARE = (4, 10): the two clock allowances in ticks of the author's script (it had (2, 5) of its 0.2 s ticks). The
author tried six pairs and the attack calls that tuning. They are used by these three rules only.

Under the fixed tie orders of the two documents these rules play as the scripts did. Under tie="random" they
share the guard of maze_players.py: safe_now, home_command and flee_command count every way the follower's ties can
fall, which the scripts did not do (they had fixed ties).
"""

from __future__ import annotations

from fastenough.design.maze_grid import do, imagine, on_floor, over
from fastenough.design.maze_players import (fetch_options, flee_command, home_command, on_strip_with_nothing,
                                            safe_now)

SPARE = (4, 10)


def fits(s, k, spare):
    """The author's clock check, which leaves the follower out: after the fetch, the walk to the nearer door by a
    straight count of cells, plus `spare` ticks, still ends by the last tick."""
    after, maze = do(s, ("fetch", k)), s.room.maze
    walk = min(maze.walk[after.robot][door] for door in maze.doors) * s.room.robot_ticks
    return k in after.bag and not over(after) and after.t + walk + spare <= s.room.run_ticks


def _as_played(s, memory=None, two_doors=False, hold=0):
    """The author's simple rule as the author's script played it (calc_round2/d1b.py, make_rule('value')). Its
    clock checks leave the follower out, it counts a fetch only from where it stands, and with an empty bag and
    nothing safe in the maze it flees and does not go home.
    two_doors, hold: the attacker's two additions, see four_line_rule. `memory` keeps since when it holds out."""
    room, on_strip = s.room, s.robot in s.room.maze.on_strip
    walk_home = min(room.maze.walk[s.robot][door] for door in room.maze.doors) * room.robot_ticks
    if s.bag and not on_strip and s.t + walk_home + SPARE[1] >= room.run_ticks:
        home = home_command(s)
        if home:
            return home
    floor = on_floor(s)
    options = fetch_options(s, lambda state, k: fits(state, k, SPARE[0]) and safe_now(state, k), two_doors=two_doors)
    if hold and on_strip and not s.bag and floor:
        memory.setdefault("since", s.t)
        if s.t - memory["since"] < hold:  # holding out: only the most valuable items on the floor are looked at
            top = max(room.items[k][1] for k in floor)
            options = [option for option in options if option[2] == top]
    if options:
        command = min(options)[1]
        if command[0] == "fetch" and memory is not None:
            memory.pop("since", None)
        return command
    if on_strip:
        return on_strip_with_nothing(s)
    return (home_command(s) if s.bag or not floor else None) or flee_command(s)


def author_simple(obs):
    """The design author's "fair simple rule" as played: see _as_played. Kept to reproduce the design's 6 of 13."""
    return _as_played(imagine(obs))


def lure_rule():
    """A fresh player: the author's lure rule as the author's script played it (calc_round2/d1_feint_lib.py, K=2).
    On the strip with an empty bag it looks at the most valuable item among those it could fetch at once and be
    home in time. If that item is safe now it fetches it. If not, it goes to the door farther from the item and
    waits there, 2 ticks at a time, until the follower is within 2 cells of that door or it has waited 40 times.
    In every other case it is author_simple. The attack's finding 1: it never lures for an item behind the
    follower, since such an item is not among those it could fetch at once."""
    memory = {"waits": 0}

    def player(obs):
        s = imagine(obs)
        room, maze = s.room, s.room.maze
        floor = [k for k in on_floor(s) if fits(s, k, SPARE[0])] if s.robot in maze.on_strip and not s.bag else []
        if floor:
            target = max(floor, key=lambda k: (room.items[k][1], -maze.walk[s.robot][room.items[k][0]]))
            if safe_now(s, target):
                memory["waits"] = 0
                return ("fetch", target)
            near = min(maze.doors, key=lambda door: maze.walk[door][room.items[target][0]])
            far = [door for door in maze.doors if door != near][0]
            if maze.roll.get(s.follower, {}).get(maze.front[far], 99) > 2 and memory["waits"] < 40:
                if s.robot != far:
                    return ("go", far)
                memory["waits"] += 1
                return ("wait", 2)
            memory["waits"] = 0
        return _as_played(s)

    return player


def four_line_rule():
    """A fresh player: the attacker's four-line rule as the attacker's script played it (calc_attack_round2/
    players.py, gen_rule(2, False, True, 40, 0)). It is author_simple with two changes: on the strip it counts
    every fetch from the other door too, and for its first 4 seconds on the strip with an empty bag it looks only
    at the most valuable item on the floor. Its clock checks still leave the follower out."""
    memory = {}
    return lambda obs: _as_played(imagine(obs), memory, two_doors=True, hold=40)
