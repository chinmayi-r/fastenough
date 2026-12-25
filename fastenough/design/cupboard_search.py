"""Players of the hidden cupboards that search. The rules are in cupboard_grid.py, thinking time in
cupboard_thinking.py.

`plan` does not know what the closed cupboards hold. It draws FILLINGS guesses of it from the player's own belief
(cupboard_belief.guess_fillings: from the observation and a stream of the player's own, never from the room),
makes one copy of the rules for each guess, and looks for the one line of play that brings home the most on
average over those copies. A line is a list of steps:
    visit k         open cupboard k and, if its item is inside and the bag has room, take it
    take k          for an opened cupboard whose item is still inside
    home by a door
    go to a junction beside the robot, or wait 10 ticks     (only with the cart in the room: with no cart a walk
                                                             that brings nothing and a wait can gain nothing)
The search is a beam over layers of time. A layer is LAYER ticks long. Lines are sorted into layers by the tick
they have reached, so a line is only measured against lines that are about as far into the run (the maze task's
search groups its lines by the tick for the same reason). Layer by layer, the best WIDTH lines of the layer are
played on by every step, in every copy; a new line that is still in the same layer and ranks among its best WIDTH
is played on as well. Lines are ranked by a hand-made guess, averaged over the copies: value on the strip, plus
BAG_WEIGHT of the value in the bag if a door can still be walked to in time, plus TICK_WEIGHT for every tick left.

What this search is NOT, so that nobody reads more into it:
  - It is not proven to find the best play. "Best" always means "best found". It keeps WIDTH lines for every 2
    seconds of the run, where the maze task's search keeps 40 for every tick: with the cart it is much the
    narrower search of the two. The report's --width and --fillings make it wider.
  - A line is one fixed order of visits. It cannot say "if k is empty, go elsewhere": only the take after an
    opening depends on what is found. The search makes up for that by planning again after every opening, with
    what it has seen. (The paper's search weighed both outcomes of the next opening; this one does not.)
  - Under tie="random" each copy also guesses the cart's ties, each from a stream of its own. So, as in the maze
    task, the first command of every line must hold whichever way the ties fall (cupboard_cart.holds), and every
    later command is checked the same way before it is given (next_safe).
With foresight every copy holds what the room really holds: UNFAIR, an upper reference. Under tie="random" with
the cart it still plans over FILLINGS copies, which then differ only in their guess of the ties; otherwise over
one copy with FILLINGS times the width. Either way it plays about as many commands as the fair search.

<<< TWO CHOICES OF THE BUILDER, NOT OF THE OWNER, made after the example room was played with the cart and before any
generated room was played. Both change how the search works, not a number; neither was tried on a generated room. >>>
  1. The search keeps its line and plans again only when it has learnt something (an opening), or its line is
     used up, or the line's next command fails its check. A first version planned afresh at every ask, as the
     maze task's search does. On the example room with the cart it scored 1 of 8, below a thinker that followed
     one plan (3 of 8): each new plan came with new guesses of the ties and undid the last one (the maze task's
     notes name the same fault).
  2. Lines are sorted by time (the layers above). The first version kept the best lines at each count of steps,
     which sets a line that waited against lines that had already fetched, and so never waits for the cart.
One seen room is not a result. The two are written here so that they are not silent.

Every number in this file, FROZEN on Dec 8, 2026, before any generated room was played. FILLINGS, WIDTH and LAYER
were set for speed on the laptop, not for strength, and were tried at no other value on a generated room:
    FILLINGS = 8        guesses of what the closed cupboards hold
    WIDTH = 20          lines played on in every layer
    LAYER = 20          ticks in a layer
    BAG_WEIGHT = 0.9, TICK_WEIGHT = 0.002   the paper helper's (calc_docB/e12.py, `prio`: 0.9, and 0.004 for a
                        tick of 0.2 s). Not tried at another value.

Search steps (Dec 18, the checklist's condition 8): `STEPS` (a maze_search.Steps) counts one step for every command
played forward in one copy of the rules inside `plan`, that is every call of cupboard_grid.do in `_step` (a visit
is two commands, open and take, so two steps; a step played in FILLINGS copies is FILLINGS steps). Not counted: the
`problem` checks, the ranking, `holds`, and anything outside `plan`. The same count as the maze's and people
walking's, so the three can be set side by side. The runner cupboard_3d.py resets it before a run and writes
steps_max, steps_total and plans. Counting changes no decision (test_cupboard_3d.py).
"""

from __future__ import annotations

from fastenough.design.cupboard_belief import guess_fillings
from fastenough.design.cupboard_cart import fall_back, holds, stand_for
from fastenough.design.cupboard_grid import closed, do, imagine, inside, legal, over, problem
from fastenough.design.cupboard_players import fair_simple
from fastenough.design.maze_search import Steps

FILLINGS, WIDTH, LAYER = 8, 20, 20
STEPS = Steps()
BAG_WEIGHT, TICK_WEIGHT = 0.9, 0.002


def _worth(s, numbers):
    return sum(s.room.cupboards[k][1] for k in numbers)


def _hope(s):
    """The hand-made guess of what one copy's state is worth, for ranking lines."""
    if s.caught:
        return _worth(s, s.home)
    room, maze = s.room, s.room.maze
    to_door = min(maze.walk[s.robot][door] for door in maze.doors) * room.robot_ticks
    in_time = s.t + to_door <= room.run_ticks
    return _worth(s, s.home) + (BAG_WEIGHT * _worth(s, s.bag) if in_time else 0) + TICK_WEIGHT * (room.run_ticks - s.t)


def _step(s, step):
    """One copy's state after a step of a line. A step that may not be given in this copy is left out there."""
    kind, k = step
    if kind != "visit":
        if problem(s, step):
            return s
        STEPS.this += 1  # one step: one command played forward in one copy of the rules
        return do(s, step, False)
    if problem(s, ("open", k)):
        return s
    STEPS.this += 1
    s = do(s, ("open", k), False)
    if problem(s, ("take", k)):
        return s
    STEPS.this += 1
    return do(s, ("take", k), False)


def _steps(s, copies, cart):
    """The steps tried from a state: see the top of this file. A cupboard that is empty in every copy, or that
    cannot be reached and opened before the last tick, is not visited."""
    room, maze = s.room, s.room.maze
    walk = lambda k: maze.walk[s.robot][room.cupboards[k][0]] * room.robot_ticks
    in_time = lambda k: s.t + walk(k) + room.open_ticks <= room.run_ticks
    steps = [("visit", k) for k in closed(s) if in_time(k) and any(copy.room.full[k] for copy in copies)]
    steps += [("take", k) for k in inside(s) if len(s.bag) < room.bag]
    steps += [("home", door) for door in maze.doors if door != s.robot]
    if cart:
        steps += [("go", cell) for cell in maze.near[s.robot] if cell in maze.junctions] + [("wait", 10)]
    return steps


def _too_late(s, k):
    """True if a plain count of ticks shows cupboard k cannot be reached, opened (if closed), picked from and
    left for the nearer door by the last tick."""
    room, maze, cell = s.room, s.room.maze, s.room.cupboards[k][0]
    cells = maze.walk[s.robot][cell] + min(maze.walk[cell][door] for door in maze.doors)
    return s.t + cells * room.robot_ticks + stand_for(s, k) > room.run_ticks


def plan(obs, width=WIDTH, fillings=FILLINGS, truth=None):
    """`_plan`, with its search steps counted into STEPS (one plan, however it ended)."""
    try:
        return _plan(obs, width, fillings, truth)
    finally:
        STEPS.done()


def _plan(obs, width=WIDTH, fillings=FILLINGS, truth=None):
    """The best line of play found from what is seen, as a list of commands; empty if nothing can be gained.
    A visit is written as two commands, ("open", k) then ("take", k); whoever follows the line leaves the take
    out when the cupboard turned out empty or the bag is full (`next_safe` does).
    truth: UNFAIR, what every cupboard really holds, as cupboard_grid.unfair_truth gives it. None: fair."""
    cart, careful = obs["follower"] is not None, obs["rules"]["tie"] == "random"
    if truth is None:
        guesses = guess_fillings(obs, fillings)
    elif cart and careful:
        guesses = [truth] * fillings  # the copies differ only in their guess of the cart's ties
    else:
        guesses, width = [truth], width * fillings
    roots = tuple(imagine(obs, guess, f" number {n}") for n, guess in enumerate(guesses))
    mean = lambda numbers: sum(numbers) / len(roots)
    if not roots[0].bag and all(_too_late(roots[0], k) for k in closed(roots[0]) + inside(roots[0])):
        return []  # a straight count that leaves the cart out already shows nothing more can be brought home
    best = (mean(_worth(s, s.home) for s in roots), -obs["tick"], None)  # (value on the strip, minus the tick, line)
    layers = {obs["tick"] // LAYER: {None: (0, roots, None)}}  # layer -> {how the copies stand: (rank, copies, line)}
    for layer in range(obs["tick"] // LAYER, obs["run_ticks"] // LAYER + 1):
        played = set()
        while True:
            top = sorted(layers.get(layer, {}).items(), key=lambda item: item[1][0], reverse=True)[:width]
            todo = [item for item in top if item[0] not in played]
            if not todo:
                break
            for key, (_, copies, line) in todo:
                played.add(key)
                lead = next(s for s in copies if not over(s))  # the copy the steps are listed from
                for step in _steps(lead, copies, cart):
                    first = ("open", step[1]) if step[0] == "visit" else step
                    if line is None and careful and not holds(roots[0], first):
                        continue  # the first command of a line: no guess of the ties is trusted for it
                    after = tuple(_step(s, step) for s in copies)
                    if after == copies:
                        continue  # the step could be given in no copy
                    longer = (line, step)
                    value = (mean(_worth(s, s.home) for s in after), -mean(s.t for s in after))
                    if value > best[:2]:
                        best = value + (longer,)
                    reached = [s.t for s in after if not over(s)]
                    if reached:  # in some copy the run goes on: the line goes into the layer of that copy's tick
                        entry = (mean(_hope(s) for s in after), after, longer)
                        later = max(layer, reached[0] // LAYER)  # never into a layer that is done
                        layers.setdefault(later, {}).setdefault(tuple(s[1:] for s in after), entry)
    commands, line = [], best[2]
    while line:
        line, (kind, k) = line
        commands += [("take", k), ("open", k)] if kind == "visit" else [(kind, k)]
    return commands[::-1]


def next_safe(line, obs):
    """The next command of `line`, taken off its front, if it may be given now and holds in the copy of the rules
    built from `obs` (cupboard_cart.holds: it cannot get the robot caught, whichever way the ties fall). A "take"
    from a cupboard that turned out empty, or with a full bag, is left out: that is how a line is written, not a
    failure. Any other command that fails drops the whole line. Returns the command, or None when the line is
    used up or was dropped."""
    while line:
        command = line.pop(0)
        if not legal(obs, command) and command[0] == "take" and command[1] in obs["opened"]:
            continue  # the take of a visit whose cupboard was empty, or that the bag has no room for
        if legal(obs, command) and holds(imagine(obs), command):
            return command
        line.clear()
    return None


def search_player(width=WIDTH, fillings=FILLINGS, truth=None):
    """A fresh search program for one run. It plans at the start, again after every opening (it has learnt
    something), and again when its line is used up or the line's next command fails its check (next_safe).
    Between those moments it follows its line. With no line worth following it does cupboard_cart.fall_back
    (waits on the strip, or goes home).
    truth: UNFAIR, the foresight reference: what every cupboard holds, handed over by whoever runs the game."""
    memory = {"line": [], "known": None}

    def think(obs):
        memory["line"], memory["known"] = plan(obs, width, fillings, truth), set(obs["opened"])

    def player(obs):
        fresh = memory["known"] != set(obs["opened"]) or not memory["line"]
        if fresh:
            think(obs)
        command = next_safe(memory["line"], obs)
        if command is None and not fresh:  # the old line failed its check: plan again at once
            think(obs)
            command = next_safe(memory["line"], obs)
        return command or fall_back(obs)

    return player


def plan_once_then_fair_simple(width=WIDTH, fillings=FILLINGS, rule=fair_simple):
    """A fresh player that plans at tick 0 over what it sees then, follows that plan, and then plays fair_simple
    (or `rule`). It gives up its plan at a command that no longer holds (next_safe)."""
    memory = {}

    def player(obs):
        if "line" not in memory:
            memory["line"] = plan(obs, width, fillings)
        return next_safe(memory["line"], obs) or rule(obs)

    return player
