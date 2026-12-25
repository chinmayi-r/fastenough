"""The grid version of "part of the room is hidden" (idea 12 of the idea doc): the rules. Pure Python, no
simulator, no AI model. The paper design is results/tasks_dec08/doc_ideas_B.md, section "Idea 12", part 6.

Yesterday's stock list says what each cupboard held. Overnight another shift worked some zones and took things
out. A cupboard shows what it holds only after the robot has opened it. The robot carries what it finds to the
safe strip. The room is a maze of the follower task (maze_map.py); a cupboard stands on a shelf place of a bay.
Time is in ticks, 10 ticks = 1 second.

Commands, each a pair. A command runs to its end and is never interrupted; the player is asked again only then.
    ("open", k)     go and open cupboard k: walk the shortest way to its cell, then stand open_ticks
    ("take", k)     take what is in k: walk to its cell (no step if the robot is there), then stand pick_ticks
    ("home", door)  go home by that door: walk the shortest way to the door, a cell of the strip
    ("go", cell)    walk the shortest way to a junction
    ("wait", n)     stand for n ticks

THE SETTINGS. Every convention the paper left unwritten is a named setting of a Room. The defaults:
    clock="cart"        Which clock lies under the idea. The owner's choice; both are built so both can be measured.
                        "cart": the maze task's follower is in the room, contact ends the run, 500 ticks.
                        "short_run": no cart, 300 ticks (the paper helper's version; only the end is a clock).
    follower_ticks=5    The cart's ticks for one cell (clock="cart"). The maze task's default is 6.
    robot_ticks=4 (one cell), open_ticks=10, pick_ticks=10, bag=3, run_ticks=500 or 300 by the clock.
    chances=(0.5, 0.2, 0.9)   A zone was worked overnight with chance 0.5. A cupboard is full with chance 0.2 in
                        a worked zone and 0.9 in a zone not worked. The robot is told the three numbers.
    tie, first, contact, robot_tie, follower_offset, seed: the maze task's settings, unchanged (maze_grid.py).
Rules with no setting, written here so that none is silent:
    - The robot stands on the cupboard's own cell to open it and to pick from it (the paper: "at the bay end").
    - A cupboard holds its listed item or nothing. Opening a cupboard twice is refused. A full bag does not stop
      an opening. "take" is refused for a cupboard that is closed, was empty, or was emptied, and with a full bag.
    - "home" takes a door and "go" a junction; neither takes the robot's own cell.
    - All walking, the cart, the strip and the last tick are the maze task's: every command is played by
      maze_grid.do on the same moment written as a state of the maze task (`mirror`). So: items count the moment
      the robot steps onto any strip cell; a step, an opening or a pick that would end after the last tick is not
      made, one that ends exactly on it counts; caught means the bag is lost and the run ends.
    - An opening that is cut short (caught, blocked, out of time) shows nothing.
    - Score: value on the strip at the end, divided by the value really in the room (or by `out_of`).
    - The zones, and that a room drawn empty is drawn again: cupboard_rooms.py (`zone_of`, `draw_fill`).
What a player sees is `observe`: never what a closed cupboard holds, and never which zones were worked (the room
does not even store that).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from fastenough.design import maze_grid
from fastenough.design.maze_map import maze_of

CLOCKS = {"cart": 500, "short_run": 300}  # the clock under the idea -> the ticks a run lasts
CHANCES = (0.5, 0.2, 0.9)  # a zone was worked; a cupboard is full in a worked zone; full in a zone not worked
RULES = ("follower_ticks", "robot_ticks", "open_ticks", "pick_ticks", "tie", "first", "contact", "robot_tie",
         "follower_offset")
NEVER = 10 ** 9  # the "ticks for one cell" of a cart that is not there: it never steps


@dataclass(frozen=True)
class Room:
    """One room. `cupboards` maps a cupboard's number k (0, 1, 2, ...) to (cell, listed value, zone).
    `full` is HIDDEN from players: k -> True if the listed item is really inside. `rows` is the drawing."""
    rows: tuple
    cupboards: dict
    full: dict
    robot: tuple
    follower: tuple = None  # the cart's start cell; None under clock="short_run"
    clock: str = "cart"
    bag: int = 3
    follower_ticks: int = 5
    robot_ticks: int = 4
    open_ticks: int = 10
    pick_ticks: int = 10
    run_ticks: int = 500
    chances: tuple = CHANCES
    tie: str = "random"
    first: str = "follower"
    contact: str = "ends"
    robot_tie: str = "NESW"
    follower_offset: int = 0
    seed: object = 0

    def __post_init__(self):
        if self.clock not in CLOCKS or (self.clock == "cart") != (self.follower is not None):
            raise ValueError('clock is "cart" (with a follower cell) or "short_run" (with follower=None)')
        if sorted(self.cupboards) != list(range(len(self.cupboards))) or sorted(self.full) != sorted(self.cupboards):
            raise ValueError("cupboards are numbered 0, 1, 2, ... and `full` has one entry for each")
        self.as_maze(0)  # the maze task's Room checks tie, first, contact and robot_tie

    @property
    def maze(self):
        return maze_of(self.rows)

    def as_maze(self, stand):
        """This room as a room of the maze task in which "fetch k" is: walk to cupboard k, then stand `stand`
        ticks. Its bag never fills (99), so a full bag does not stop an opening. Made once for each `stand`."""
        made = self.__dict__.setdefault("_mazes", {})  # kept beside the fields; not a field, so rooms compare as before
        if stand not in made:
            items = {k: (cell, value, 0) for k, (cell, value, _) in self.cupboards.items()}
            every = self.follower_ticks if self.follower is not None else NEVER
            made[stand] = maze_grid.Room(self.rows, items, self.robot, self.follower, 99, every, self.robot_ticks,
                                         stand, self.run_ticks, self.tie, self.first, self.contact, self.robot_tie,
                                         self.follower_offset, self.seed)
        return made[stand]


class State(NamedTuple):
    """One moment of a run. seen[k]: None while cupboard k is closed, then True (its item was inside) or False.
    taken, bag and home hold cupboard numbers: every item picked so far, those in the bag, those on the strip."""
    room: Room
    t: int
    robot: tuple
    follower: tuple
    seen: tuple
    bag: tuple = ()
    home: tuple = ()
    taken: tuple = ()
    caught: bool = False
    blocked: bool = False  # contact="blocks" only: the cart stopped the last command


def start(room):
    return State(room, 0, room.robot, room.follower, (None,) * len(room.cupboards))


def over(s):
    return s.caught or s.t >= s.room.run_ticks


def closed(s):
    """The numbers of the cupboards that have not been opened."""
    return [k for k, was in enumerate(s.seen) if was is None]


def inside(s):
    """The numbers of the cupboards that were opened, held their item, and still hold it."""
    return [k for k, was in enumerate(s.seen) if was and k not in s.taken]


def mirror(s, stand=0):
    """The same moment as a state of the maze task, so that the maze task's code moves the robot and the cart."""
    return maze_grid.State(s.room.as_maze(stand), s.t, s.robot, s.follower, s.bag, s.home, s.caught, s.blocked)


def problem(s, command):
    """Why `command` may not be given in state s, or None when it may."""
    if over(s):
        return "the run is over"
    if not (isinstance(command, tuple) and len(command) == 2):
        return "a command is a pair such as ('open', 2)"
    (kind, arg), maze = command, s.room.maze
    if kind == "open":
        return None if arg in closed(s) else "open takes the number of a closed cupboard"
    if kind == "take":
        if arg not in inside(s):
            return "take takes a cupboard that was opened, held its item and still holds it"
        return "the bag is full" if len(s.bag) >= s.room.bag else None
    if kind == "home":
        return None if arg in maze.doors and arg != s.robot else "home takes a door, and not the robot's own cell"
    if kind == "go":
        return None if arg in maze.junctions and arg != s.robot else "go takes a junction, and not the robot's own cell"
    if kind == "wait":
        return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
    return "the commands are open, take, home, go and wait"


def do(s, command, check=True):
    """The state after `command` has run to its end: the one function that advances the world.
    A command that is not legal raises ValueError (check=False skips the test, for a search that lists legal ones)."""
    why = problem(s, command) if check else None
    if why:
        raise ValueError(f"{command!r}: {why}")
    room, (kind, arg), seen, taken = s.room, command, s.seen, s.taken
    if kind in ("open", "take"):
        stand = room.open_ticks if kind == "open" else room.pick_ticks
        after = maze_grid.do(mirror(s, stand), ("fetch", arg), False)
        bag, done = after.bag, arg in after.bag  # done: the walk and the standing ran to their end
        if kind == "open":
            bag = tuple(k for k in bag if k != arg)  # looking is not picking
            if done:
                seen = seen[:arg] + (bool(room.full[arg]),) + seen[arg + 1:]
        elif done:
            taken = taken + (arg,)
    else:
        after = maze_grid.do(mirror(s), command if kind == "wait" else ("go", arg), False)
        bag = after.bag
    return State(room, after.t, after.robot, after.follower, seen, bag, after.home, taken, after.caught, after.blocked)


def observe(s):
    """What a player may see, as a plain dict: the map, yesterday's list as {k: (cell, listed value)}, the zones as
    {zone: [k, ...]}, the three chances, what each opened cupboard held as {k: True or False}, the opened cupboards
    whose item is still inside, the bag as {k: value}, the points on the strip, the cart's cell (None: no cart),
    the clock, the settings (under "rules"), the tick. Nothing about a closed cupboard but its line of the list."""
    room, maze, zones = s.room, s.room.maze, {}
    for k, (_, _, zone) in sorted(room.cupboards.items()):
        zones.setdefault(zone, []).append(k)
    return {"tick": s.t, "run_ticks": room.run_ticks, "clock": room.clock, "robot": s.robot, "follower": s.follower,
            "blocked": s.blocked, "bag": {k: room.cupboards[k][1] for k in s.bag}, "bag_size": room.bag,
            "banked": sum(room.cupboards[k][1] for k in s.home),
            "list": {k: room.cupboards[k][:2] for k in sorted(room.cupboards)}, "zones": zones,
            "chances": room.chances, "opened": {k: was for k, was in enumerate(s.seen) if was is not None},
            "inside": inside(s), "map": room.rows, "doors": list(maze.doors), "junctions": list(maze.junctions),
            "rules": {name: getattr(room, name) for name in RULES}}


def imagine(obs, guess=None, name=""):
    """A state in a copy of the rules built from an observation alone, for a player to try commands on with `do`.
    guess: {k: True or False}, what the player supposes each closed cupboard holds. None: each holds its listed
    item. The copy cannot hold the truth: it is built from `obs` and the guess only. Under tie="random" its ties
    are settled by a stream of the player's own, named by `name` and the tick, as in the maze task."""
    opened, zone = obs["opened"], {k: zone for zone, numbers in obs["zones"].items() for k in numbers}
    full = {k: opened[k] if k in opened else (True if guess is None else bool(guess[k])) for k in obs["list"]}
    cupboards = {k: (cell, value, zone[k]) for k, (cell, value) in obs["list"].items()}
    room = Room(obs["map"], cupboards, full, obs["robot"], obs["follower"], obs["clock"], obs["bag_size"],
                run_ticks=obs["run_ticks"], chances=obs["chances"],
                seed=f"a player's guess{name} at tick {obs['tick']}", **obs["rules"])
    taken = tuple(k for k, was in sorted(opened.items()) if was and k not in obs["inside"])
    home = tuple(k for k in taken if k not in obs["bag"])
    return State(room, obs["tick"], obs["robot"], obs["follower"], tuple(opened.get(k) for k in sorted(cupboards)),
                 tuple(sorted(obs["bag"])), home, taken, False, obs["blocked"])


def unfair_truth(room):
    """UNFAIR: what every cupboard really holds, {k: True or False}. No fair player may be given this."""
    return dict(room.full)


def legal(obs, command):
    """True if `command` may be given by a player that sees `obs`."""
    return problem(imagine(obs), command) is None


def score(s, out_of=None):
    """Value on the strip divided by the value really in the room. out_of: divide by this number in its place."""
    room = s.room
    really = sum(value for k, (_, value, _) in room.cupboards.items() if room.full[k])
    return sum(room.cupboards[k][1] for k in s.home) / (out_of or really)


def play(room, player, log=None):
    """One run. `player` maps an observation to a command and is asked only when the last command has ended.
    log: a list to which (observation, command, state after) is added for every command. Returns the last state."""
    s = start(room)
    while not over(s):
        obs = observe(s)
        command = player(obs)
        s = do(s, command)
        if log is not None:
            log.append((obs, command, s))
    return s
