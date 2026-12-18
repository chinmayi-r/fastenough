"""The grid version of the follower in the maze: the rules. Pure Python, no simulator, no AI model.

The task is design 1 of results/tasks_dec08/designs_round2.md, with the changes asked for in attack_on_round2.md.
A robot fetches items from a maze of aisles one cell wide and carries them to the safe strip. A slow cart, the
follower, always walks a shortest way to the robot's cell and never enters the strip. Items on shelves the robot
knows are "called" during the run: only then are they there to fetch. Time is in ticks, 10 ticks = 1 second.

Commands, each a pair. A command runs to its end and is never interrupted; the player is asked again only then.
    ("go", cell)    walk the shortest way to a junction or a door
    ("fetch", k)    walk the shortest way to item k, then pick it
    ("wait", n)     stand for n ticks

THE SETTINGS. Every convention the design left unwritten is a named setting of a Room. The defaults:
    tie="random"        The follower's choice between equally short ways, and between two doors when the robot on
                        the strip is equally far from both. "random": by chance, from a stream fixed by the room's
                        seed (one draw per step of the follower for a way, one draw per run for the door; the
                        steps are counted, not the ticks). Or the four letters in a fixed order, such as "NESW"
                        (the design author's) or "WSEN": the follower takes the first direction in the string that
                        is a shortest way, and of two doors the one lying further in the direction of the first
                        letter that tells them apart ("NESW": the upper door).
    first="follower"    Who moves first when both step on one tick. "follower" (the author's): it steps toward the
                        cell the robot is leaving, then the robot steps. "robot": the robot steps, then the follower.
    contact="ends"      "ends": robot and follower on one cell end the run, the bag is lost, the strip's items count.
                        This is a stress test: a real cart stops. "blocks": the follower never enters the robot's
                        cell and nothing ends; a robot step onto the follower's cell is not made, its ticks pass,
                        and the command ends there (State.blocked is then True).
    robot_tie="NESW"    Which of two equally short ways the robot walks: the first direction in the string.
    follower_offset=0   The follower steps on every tick t > 0 where t - follower_offset divides by follower_ticks.
    follower_ticks=6, robot_ticks=4 (one cell), pick_ticks=10, run_ticks=500, bag=3 (items the bag holds).
Rules with no setting, written here so that none is silent:
    - On the strip the robot's nearest door is counted in steps along the strip. The follower goes to the aisle cell
      in front of that door and stands there.
    - Items count the moment the robot steps onto any strip cell. A step or pick that would end after the last tick
      is not made. One that ends exactly on the last tick counts.
    - A pick takes pick_ticks standing on the item's cell; the item is in the bag when they have passed.
    - Only an item on the floor now may be fetched, and not with a full bag. "go" to the robot's own cell is refused.
    - Score: value on the strip at the end, divided by the value of all items (or by `out_of`, see score).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from fastenough.design.maze_follower import follower_step
from fastenough.design.maze_map import maze_of

RULES = ("follower_ticks", "robot_ticks", "pick_ticks", "tie", "first", "contact", "robot_tie", "follower_offset")


@dataclass(frozen=True)
class Room:
    """One room. `items` maps an item's number k to (cell, value, tick it is called); tick 0: there from the start.
    `rows` is the drawing (maze_map.py). `seed` names the stream that settles ties under tie="random"."""
    rows: tuple
    items: dict
    robot: tuple
    follower: tuple
    bag: int = 3
    follower_ticks: int = 6
    robot_ticks: int = 4
    pick_ticks: int = 10
    run_ticks: int = 500
    tie: str = "random"
    first: str = "follower"
    contact: str = "ends"
    robot_tie: str = "NESW"
    follower_offset: int = 0
    seed: object = 0

    def __post_init__(self):
        letters = lambda order: sorted(order) == sorted("NESW")
        if not ((self.tie == "random" or letters(self.tie)) and letters(self.robot_tie)
                and self.first in ("follower", "robot") and self.contact in ("ends", "blocks")):
            raise ValueError("a setting has a value that is not listed at the top of maze_grid.py")

    @property
    def maze(self):
        return maze_of(self.rows)


class State(NamedTuple):
    """One moment of a run. bag and home hold item numbers, sorted."""
    room: Room
    t: int
    robot: tuple
    follower: tuple
    bag: tuple = ()
    home: tuple = ()
    caught: bool = False
    blocked: bool = False  # contact="blocks" only: the follower stopped the last command


def start(room):
    return State(room, 0, room.robot, room.follower)


def over(s):
    return s.caught or s.t >= s.room.run_ticks


def on_floor(s):
    """The numbers of the items that have been called by now and not picked."""
    return sorted(k for k, item in s.room.items.items() if item[2] <= s.t and k not in s.bag and k not in s.home)


def _advance(room, maze, t, r, f, ticks, step_to):
    """`ticks` go by with the robot standing on r; on the last of them it steps onto `step_to` (None: it stays).
    Returns (tick, robot, follower, status). status: "ok", "caught", "blocked", or "over" (the run ended first)."""
    every, end = room.follower_ticks, t + ticks
    steps, last = step_to is not None and end <= room.run_ticks, min(end, room.run_ticks)
    k = t + every - (t - room.follower_offset) % every  # the follower's next step
    while k <= last:
        if k == end and steps and room.first == "robot":
            break  # both step on this tick and the robot goes first: the follower's step is made below
        f = follower_step(room, maze, f, r, k)
        if f == r:
            return k, r, f, "caught"
        k += every
    if end > room.run_ticks:
        return room.run_ticks, r, f, "over"
    status = "ok"
    if step_to is not None:
        if step_to == f and room.contact == "ends":
            return end, step_to, f, "caught"
        if step_to == f:
            status = "blocked"
        else:
            r = step_to
        if k == end:
            f = follower_step(room, maze, f, r, k)
            if f == r:
                return end, r, f, "caught"
    return end, r, f, status


def problem(s, command):
    """Why `command` may not be given in state s, or None when it may."""
    if over(s):
        return "the run is over"
    if not (isinstance(command, tuple) and len(command) == 2):
        return "a command is a pair such as ('go', (2, 1))"
    kind, arg = command
    if kind == "go":
        ok = arg in s.room.maze.nodes and arg != s.robot
        return None if ok else "go takes a junction or a door, and not the robot's own cell"
    if kind == "fetch":
        if len(s.bag) >= s.room.bag:
            return "the bag is full"
        return None if arg in on_floor(s) else "fetch takes the number of an item on the floor now"
    if kind == "wait":
        return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
    return "the commands are go, fetch and wait"


def do(s, command, check=True):
    """The state after `command` has run to its end: the one function that advances the world.
    A command that is not legal raises ValueError (check=False skips the test, for a search that lists legal ones)."""
    why = problem(s, command) if check else None
    if why:
        raise ValueError(f"{command!r}: {why}")
    room, maze, (kind, arg) = s.room, s.room.maze, command
    t, r, f, bag, home, status = s.t, s.robot, s.follower, s.bag, s.home, "ok"
    if kind == "wait":
        t, r, f, status = _advance(room, maze, t, r, f, arg, None)
    else:
        for cell in maze.way(r, arg if kind == "go" else room.items[arg][0], room.robot_tie):
            t, r, f, status = _advance(room, maze, t, r, f, room.robot_ticks, cell)
            if status != "ok":
                break
            if bag and r in maze.on_strip:  # items count the moment the robot steps onto the strip
                home, bag = tuple(sorted(home + bag)), ()
        if kind == "fetch" and status == "ok":
            t, r, f, status = _advance(room, maze, t, r, f, room.pick_ticks, None)
            if status == "ok":
                bag = tuple(sorted(bag + (arg,)))
    if status == "caught":
        bag = ()  # the bag is lost; what is on the strip stays
    return State(room, t, r, f, bag, home, status == "caught", status == "blocked")


def observe(s):
    """What a player may see, as a plain dict: the whole map, the shelf places (known from the start), the items on
    the floor now as {k: (cell, value)}, the bag as {k: value}, the follower's cell, its rule and speed (under
    "rules"), the tick. It holds how many calls are still to come and nothing else about them."""
    room, maze = s.room, s.room.maze
    return {"tick": s.t, "run_ticks": room.run_ticks, "robot": s.robot, "follower": s.follower, "blocked": s.blocked,
            "bag": {k: room.items[k][1] for k in s.bag}, "bag_size": room.bag,
            "banked": sum(room.items[k][1] for k in s.home),
            "items": {k: room.items[k][:2] for k in on_floor(s)},
            "calls_left": sum(1 for item in room.items.values() if item[2] > s.t),
            "map": room.rows, "shelves": list(maze.shelves), "doors": list(maze.doors),
            "junctions": list(maze.junctions), "rules": {name: getattr(room, name) for name in RULES}}


def imagine(obs, calls=None):
    """A state in a copy of the rules built from an observation alone, for a player to try commands on with `do`.
    The copy holds the items on the floor and in the bag and no call to come. Under tie="random" its ties are
    settled by a stream of the player's own, named by the tick: the room's draws cannot be read from it. That is
    one guess; maze_ties.outcomes plays a command under every way the ties can fall.
    calls: UNFAIR, for the foresight reference only. {k: (cell, value, tick)} as unfair_calls gives them."""
    items = {k: (cell, value, 0) for k, (cell, value) in obs["items"].items()}
    items.update({k: (None, value, 0) for k, value in obs["bag"].items()})
    items.update(calls or {})
    room = Room(obs["map"], items, obs["robot"], obs["follower"], obs["bag_size"], run_ticks=obs["run_ticks"],
                seed=f"a player's guess at tick {obs['tick']}", **obs["rules"])
    return State(room, obs["tick"], obs["robot"], obs["follower"], tuple(sorted(obs["bag"])))


def unfair_calls(room, tick=0):
    """UNFAIR: the calls still to come after `tick`, {k: (cell, value, tick)}. No fair player may be given this."""
    return {k: item for k, item in room.items.items() if item[2] > tick}


def legal(obs, command):
    """True if `command` may be given by a player that sees `obs`."""
    return problem(imagine(obs), command) is None


def score(s, out_of=None):
    """Value on the strip divided by the value of all the room's items. out_of: divide by this number in its place,
    for example the best value found with foresight (the attack's change 6)."""
    return sum(s.room.items[k][1] for k in s.home) / (out_of or sum(item[1] for item in s.room.items.values()))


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
