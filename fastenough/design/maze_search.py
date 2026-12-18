"""Players of the follower in the maze that search. The rules are in maze_grid.py, thinking time in maze_thinking.py.

`plan` is a beam search over whole commands in `imagine(obs)`, the copy of the rules built from the observation
alone. It is NOT proven to find the best play: it keeps only the best `width` lines of play at every tick, ranked
by a hand-made guess (value on the strip, plus 0.75 of the value in the bag, plus a little for a follower that is
far away: the numbers of the attacker's script). So "best" here always means "best found". A wider beam finds
more and takes longer. WIDTH was set to 40 for speed on the laptop, not for strength.

What the search knows: the items on the floor and in the bag, the map, the follower's rule. It does not know the
calls to come. Only with foresight=True is it told them, which is UNFAIR and is kept as an upper reference.
Under tie="random" it cannot know the room's draws either; it plans with a stream of its own (see imagine), which
is one guess of the ties. So under tie="random" the first command of every plan must also hold whichever way the
ties fall (maze_ties.holds: not caught during it, and a way home that cannot fail is left after it). A player that
follows a stored plan checks each command the same way before giving it (next_safe), and a player with no plan
that holds starts the way home that cannot fail (fall_back). Under a fixed tie order `plan` is as it was.

A known weakness under tie="random", for CR: only the first command is held to that. The rest of each plan is
still built on one guess of the ties, and a new guess is made at every ask, so one plan can undo the last. In
room 2 at follower speed 6 the search walked about for 13 seconds with two items in its bag and brought home 6 of
13 (8 with the guard switched off; the simple rule 11). One seen room, the fixer's smoke trial: not a result.

Counting (the second review of Dec 8, "must fix" 6). The players made here carry `counts`, a dict from new_counts,
for maze_report's csv. Counting changes no command: thoughts (times `plan` was run), plans_dropped (a stored plan
whose next command failed the check of next_safe), fall_back_commands (commands that did not come from a plan).

Search steps (Dec 18, the checklist's condition 8, "the size is known"). `STEPS` counts the work of `plan`: one step is
one command played forward in one imagined copy of the rules inside `plan`, that is one call of maze_grid.do there (a
line of play grown by one command). Not counted: the states ranked and dropped without being played on, the checks of
maze_ties.holds, and anything outside `plan` (next_safe, fall_back). That count is chosen because the rules' `do` is
where the search spends its time, and it is the same count in cupboard_search.py and people_search.py (every copy and
every guessed future counts), so the three tasks can be set side by side. The runners (maze_3d.py and the others)
reset STEPS before a run and write steps_max (the largest single plan), steps_total and plans into the row. Counting
changes no decision: test_maze_3d.py holds the rows on rooms 0 to 2 to the stored ones with the counter on.
"""

from __future__ import annotations

from collections import defaultdict

from fastenough.design.maze_grid import do, imagine, legal, on_floor, over
from fastenough.design.maze_players import fair_simple, gap, idle
from fastenough.design.maze_ties import holds, way_home

WIDTH = 40  # lines of play kept at every tick


class Steps:
    """A counter of search steps for one run, read by the runners: see "Search steps" at the top of this file.
    total: steps of every plan of the run; largest: steps of the largest single plan; plans: plans made (a plan that
    found nothing to try counts as a plan of 0 steps). It changes no decision."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.total, self.largest, self.plans, self.this = 0, 0, 0, 0

    def done(self):
        """One plan has ended: close its count."""
        self.plans, self.total, self.largest, self.this = self.plans + 1, self.total + self.this, max(self.largest, self.this), 0

    def row(self) -> dict:
        return {"plans": self.plans, "steps_max": self.largest, "steps_total": self.total}


STEPS = Steps()


def plan(obs, width=WIDTH, calls=None):
    """`_plan`, with its search steps counted into STEPS (one plan, however it ended)."""
    try:
        return _plan(obs, width, calls)
    finally:
        STEPS.done()


def _plan(obs, width=WIDTH, calls=None):
    """The best line of play found from what is seen: a list of commands, empty if nothing can be gained.
    Lines of play are grouped by the tick they have reached, and tick by tick the best `width` of a group are
    played on by every command: fetch each item on the floor, go to each junction or door that can be reached
    without passing another, wait 10 ticks. Best is the most value on the strip, then the earliest tick.
    Under tie="random" a line may only begin with a command that holds whichever way the ties fall.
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
                if line is None and room.tie == "random" and not holds(root, command):
                    continue  # the first command of a line: the guess of the ties is not trusted for it
                after = do(s, command, check=False)
                STEPS.this += 1  # one step: one command played forward in the copy of the rules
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


def next_safe(line, obs):
    """The next command of `line`, taken off its front, if it may be given now and holds (maze_ties.holds, in the
    copy of the rules built from `obs`): it cannot get the robot caught, whichever way the ties fall. If not, the
    whole line is dropped. Returns the command, or None when the line is used up or was dropped."""
    if not line:
        return None
    command = line.pop(0)
    if legal(obs, command) and holds(imagine(obs), command):
        return command
    line.clear()
    return None


def new_counts():
    """The counters of one run of a player that plans: see "Counting" at the top of this file."""
    return {"thoughts": 0, "plans_dropped": 0, "fall_back_commands": 0}


def follow(line, obs, counts, then=None):
    """`next_safe(line, obs) or then(obs)` (then: fall_back if not given), counted: a command that does not come
    from the line is one fall-back command, and a line that still held a command and lost it is one plan dropped."""
    held, command = bool(line), next_safe(line, obs)
    if command is not None:
        return command
    counts["plans_dropped"] += int(held)
    counts["fall_back_commands"] += 1
    return (then or fall_back)(obs)


def fall_back(obs):
    """What a player that searches does with no plan that holds. Under tie="random", in the maze: the first
    command of the way home that cannot fail (maze_ties.way_home), if there is one. In every other case `idle`:
    wait 2 ticks on the strip; elsewhere go home by a door it can reach, or flee, as the simple rule does."""
    s = imagine(obs)
    careful = s.room.tie == "random" and s.robot not in s.room.maze.on_strip
    return (way_home(s) if careful else None) or idle(obs)


def search_player(obs, width=WIDTH, foresight=False, calls=None, counts=None):
    """The search program: it plans again every time it is asked and gives the first command of the plan. With no
    plan worth following it does `fall_back` (waits on the strip, or goes home). Under tie="random" that first
    command holds whichever way the ties fall (see plan).
    foresight=True: UNFAIR. It must then be handed `calls`, the calls to come, by whoever runs the game.
    counts: a dict from new_counts to count into, or None. Every ask is one thought; it stores no plan, so it can
    drop none; an ask with no plan worth following is one fall-back command."""
    if foresight and calls is None:
        raise ValueError("foresight needs the calls to come: pass calls=unfair_calls(state)")
    line = plan(obs, width, calls if foresight else None)
    if counts is not None:
        counts["thoughts"] += 1
        counts["fall_back_commands"] += int(not line)
    return line[0] if line else fall_back(obs)


def _plan_once(width, then):
    memory, counts = {}, new_counts()

    def player(obs):
        if "line" not in memory:
            memory["line"], counts["thoughts"] = plan(obs, width), 1
        return follow(memory["line"], obs, counts, then)

    player.counts = counts  # fall_back_commands here: every command given after the plan ended or was dropped
    return player


def plan_once_then_stand(width=WIDTH):
    """A fresh player that thinks at tick 0 only: it plans over what it sees then, follows the plan, and then
    stands on the strip, 10 ticks at a time. It gives up its plan at a command that no longer holds (next_safe);
    if that leaves it in the maze it first goes home (fall_back), since standing in an aisle is only caught."""
    on_strip = lambda obs: obs["map"][obs["robot"][1]][obs["robot"][0]] == "S"
    return _plan_once(width, lambda obs: ("wait", 10) if on_strip(obs) else fall_back(obs))


def plan_once_then_fair_simple(width=WIDTH, rule=fair_simple):
    """A fresh player that plans at tick 0 over what it sees, follows the plan, and then plays fair_simple (or
    `rule`). It gives up its plan at a command that no longer holds (next_safe)."""
    return _plan_once(width, rule)
