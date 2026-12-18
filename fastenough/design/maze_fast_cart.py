"""A short rule written for a fast cart (5 ticks a cell) in the follower in the maze. It is NOT the simple rule.

Why it exists. The second review of Dec 8, 2026 (results/tasks_dec08/second_review_two_tasks.md, part 4 and "must
fix" 9) found that at a cart of 5 ticks a cell THE simple rule (maze_players.fair_simple) paces between the two
doors and waits there while the cart closes in, where the search walks into the ring so that the cart comes after
it and then fetches behind the cart. No short rule had been written for that cart, so "no short rule is near the
search" was untested there. This file is one attempt. maze_players.py is frozen and nothing in it was changed.

The rule, in words (`fast_cart_rule`):
    1. If an item is safe now, fetch the most valuable one. (This line and "safe now" are the simple rule's own:
       one fetch ahead, and on the strip also counted from the other door.)
    2. If no item lies on the floor, or my bag is full: do what the simple rule does (wait on the strip; go home).
    3. Otherwise items lie on the floor and none is safe. Then I do not go home and I do not wait at a door. I walk
       to the junction that leaves the cart farthest from me when I arrive (the nearer junction if two are equal),
       so that the cart comes round after me, and there I look again. I take only a walk on which I cannot meet
       the cart and after which it is still 2 cells away. If I carry anything, I take only a walk from whose end
       I can still get home in time (by one walk to a door, or one to a junction and one more to a door).
    4. If there is no such junction: do what the simple rule does (home by a door I can reach, or flee; on the
       strip walk to the door farther from the cart and wait 4 ticks there).
Lines 1, 2 and 4 are fair_simple's. Line 3 is new: it looks one walk ahead and never at an item, so the rule is
still one command deep. Under tie="random" every count is made for every way the cart's ties can fall
(maze_ties.outcomes), as in maze_players.py.

Every number in it:
    MARGIN = 2 cells     the cart must still be this far away when a walk of line 3 ends. It is the simple
                         rule's margin, taken as it is and not tried at another value.
    Lines 1, 2 and 4 use the simple rule's numbers unchanged (maze_players.py: MARGIN, FLEE_FAR, home="one_stop",
    the waits of 10, 4 and 2 ticks).

<<< HOW IT WAS MADE: DEVELOPED ON SEEN ROOMS, AND SCORES WERE LOOKED AT >>> This is the one stated exception to "do
not tune on scores" in the fixer's task of Dec 8, 2026. The rule was developed on the example room and rooms 0 to
2, cart at 5 ticks a cell, fixed ties NESW. Eleven versions were tried; points of 13 in (example, room 0, 1, 2):
    THE simple rule, for comparison                                                   3  5  9  3
    v1   line 3 only with an empty bag; farthest junction, 6 cells count as far       6  7  7  5
    v2   as v1 but the nearest such junction (it walks to and fro between two)        6  7  7  6
    v3   v1, and before it "walk to a junction from which an item would be safe"      6  7  7  5
    v4   v2 with the same addition                                                    6  7  7  5
    v5   that addition alone, no line 3                                               6  7  7  5
    v6   v1 with no 6-cell limit                                                      6  7  7  5
    v7   v3 with no 6-cell limit                                                      6  7  7  5
    v8   v6, and line 3 also while carrying if home can still be reached (THIS FILE)  7  7  6  8
    v9   v8 with the 6-cell limit                                                     7  7  6  7
    v10  v8 with the addition of v3 before line 3                                     7  7  7  8
    v11  v8 but the nearest such junction                                             7  7  7  6
v8 was kept and not v10, which scored one point more over the four rooms: v10's extra line counts two commands
deep (a walk, then a fetch from where it ends), which is the start of a search. One point on four seen rooms is
no reason either way. The search (width 40) scored 9, 10, 9 and 8 on the same four rooms. At a cart of 6 ticks a
cell, where nothing was developed, this rule and the simple rule both scored 11, 11, 10 and 11. Four seen rooms
are NOT a result: nothing here says how this rule does on rooms it was not made on. It was never played on rooms
100 to 199.
"""

from __future__ import annotations

from fastenough.design.maze_grid import imagine, on_floor, over
from fastenough.design.maze_players import (MARGIN, fetch_options, flee_command, gap, home_command,
                                            on_strip_with_nothing, reached, safe_now)
from fastenough.design.maze_ties import outcomes


def as_the_simple_rule(s):
    """What fair_simple does when it fetches nothing: on the strip wait 10 ticks if the floor is empty, else walk
    to the door farther from the cart (wait 4 ticks there); in the maze go home by a door it can reach, or flee."""
    if s.robot in s.room.maze.on_strip:
        return on_strip_with_nothing(s)
    return home_command(s) or flee_command(s)


def can_get_home(s):
    """True if the robot can be on the strip by the last tick without meeting the cart, by one walk to a door or by
    one walk to a junction and one more to a door: the count of fair_simple's clock check, home="one_stop"."""
    if home_command(s) is not None:
        return True
    stops = [cell for cell in s.room.maze.junctions if cell != s.robot]
    return any(all(reached(stop, cell) and not over(stop) and home_command(stop) is not None
                   for stop in outcomes(s, ("go", cell))) for cell in stops)


def pull_the_cart(s):
    """Line 3 of the rule: ("go", junction), or None when no junction passes. A junction passes if the walk to it
    ends there, not caught and not blocked, with the cart still MARGIN cells away, and, when the robot carries
    anything, with a way home left (can_get_home). Of those, the one that leaves the cart farthest away on
    arrival; the nearer one if two are equal, the one listed first if they are equally near."""
    maze, best = s.room.maze, None
    for cell in maze.junctions:
        ends = [] if cell == s.robot else outcomes(s, ("go", cell))
        fine = lambda there: (reached(there, cell) and gap(there) >= MARGIN
                              and (not s.bag or (not over(there) and can_get_home(there))))
        if ends and all(fine(there) for there in ends):
            key = (min(gap(there) for there in ends), -maze.walk[s.robot][cell])
            if best is None or key > best[0]:
                best = (key, cell)
    return ("go", best[1]) if best else None


def fast_cart_rule(obs):
    """The short rule written for a cart at 5 ticks a cell: see the top of this file. It keeps nothing between
    commands. It is a row of maze_report beside THE simple rule, which it does not replace."""
    s = imagine(obs)
    options = fetch_options(s, lambda state, k: safe_now(state, k, MARGIN, "one_stop"), two_doors=True)
    if options:
        return min(options)[1]
    if not on_floor(s) or len(s.bag) >= s.room.bag:
        return as_the_simple_rule(s)
    return pull_the_cart(s) or as_the_simple_rule(s)
