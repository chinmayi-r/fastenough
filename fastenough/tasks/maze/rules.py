"""The follower in the maze, one tick at a time: the robot's cell, the cart's cell, the bag, the strip, the clock.

No simulator is in this file. The grid version (fastenough/design/maze_grid.py) plays a whole command in one go:
its `do` works out the tick the command ends. The 3D room moves one tick at a time, so the same rules are written
here for one tick. Nothing is new and no number is written here: every one is read from the room (rooms.Room:
robot_ticks, pick_ticks, follower_ticks, follower_offset, run_ticks, bag, first, contact). The cart's step itself is
the grid version's own function (follower.follower_step). fastenough/design/test_maze_3d.py plays the same commands
through this file and through maze_grid.do and holds the two to the same state, command by command.

The rules, each with the line of maze_grid.py it repeats:
  - The cart steps on every tick t > 0 where t - follower_offset divides by follower_ticks (_advance: k).
  - The robot counts as on the cell it is leaving until the last tick of its step; on that tick the cart steps
    first toward that cell (first="follower"), then the robot arrives; or the other way round (first="robot").
  - Cart and robot on one cell: caught, the run ends, the bag is lost (contact="ends"; _advance and do). Under
    contact="blocks" the cart does not enter the robot's cell and a robot step onto the cart's cell is not made:
    its ticks pass, and the command ends there (blocked).
  - Items count the moment the robot arrives on a strip cell (do: "items count the moment the robot steps onto the strip").
  - A pick is pick_ticks standing on the item's cell; the item is in the bag when they have passed and the robot
    was not caught (do: fetch). A full bag refuses a pick (problem).
  - A step or a pick that would end after the last tick is not made (_advance: steps, "over"); the room then stands
    until the run ends. One that ends exactly on the last tick counts.
A tick passes only in `tick`, which the 3D room calls once a step; a pick starts in `start_pick`, at no cost.
`run_command` is a whole command of the grid version (go, fetch, wait) spelt out in ticks; the 3D room's skills
and the tests both drive it, through a `step` of their own.
"""

from __future__ import annotations

from fastenough.tasks.maze.follower import follower_step


class Chase:
    """The state of one run in one room, kept in squares and ticks."""

    def __init__(self, room) -> None:
        self.room, self.maze = room, room.maze
        self.t, self.robot, self.follower = 0, room.robot, room.follower
        self.bag, self.home = (), ()
        self.caught = self.blocked = False
        self.picking: int | None = None  # the item being picked
        self.left = 0  # ticks until the pick is done

    # what the grid version's State holds, for the test that holds the two to each other

    def state(self) -> tuple:
        """(t, robot, follower, bag, home, caught, blocked): the fields of maze_grid.State after the room."""
        return (self.t, self.robot, self.follower, self.bag, self.home, self.caught, self.blocked)

    def over(self) -> bool:
        return self.caught or self.t >= self.room.run_ticks

    def on_floor(self) -> list:
        """The numbers of the items that have been called by now and not picked (maze_grid.on_floor)."""
        return sorted(k for k, item in self.room.items.items() if item[2] <= self.t and k not in self.bag and k not in self.home)

    def problem(self, command):
        """Why `command` may not be given now, or None when it may (maze_grid.problem, word for word)."""
        if self.over():
            return "the run is over"
        if not (isinstance(command, tuple) and len(command) == 2):
            return "a command is a pair such as ('go', (2, 1))"
        kind, arg = command
        if kind == "go":
            ok = arg in self.maze.nodes and arg != self.robot
            return None if ok else "go takes a junction or a door, and not the robot's own cell"
        if kind == "fetch":
            if len(self.bag) >= self.room.bag:
                return "the bag is full"
            return None if arg in self.on_floor() else "fetch takes the number of an item on the floor now"
        if kind == "wait":
            return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
        return "the commands are go, fetch and wait"

    # what may start

    def can_step(self) -> bool:
        """A step started now ends by the last tick (a step that would end after it is not made)."""
        return not self.over() and self.t + self.room.robot_ticks <= self.room.run_ticks

    def start_pick(self, k: int, ticks: int | None = None) -> bool:
        """Begin picking item k from the robot's cell, standing `ticks` (the room's pick_ticks if not given). Refused
        when the robot is not on its cell, the item is not on the floor, the bag is full, a pick is under way, or the
        pick would end after the last tick."""
        ticks = self.room.pick_ticks if ticks is None else ticks
        if (self.picking is not None or self.over() or k not in self.on_floor() or self.room.items[k][0] != self.robot
                or len(self.bag) >= self.room.bag or self.t + ticks > self.room.run_ticks):
            return False
        self.picking, self.left = k, ticks
        return True

    def _picked(self, k: int) -> None:
        """The pick of item k has run its ticks: the item is in the bag. (The hidden room's cupboards hang their own
        rule on this: an opening shows the content and takes nothing.)"""
        self.bag = tuple(sorted(self.bag + (k,)))

    def begin_command(self) -> None:
        """A new command starts afresh: `blocked` says whether the cart stopped the LAST command (maze_grid.State)."""
        self.blocked = False

    # one tick

    def _cart_due(self) -> bool:
        return self.follower is not None and self.t > 0 and (self.t - self.room.follower_offset) % self.room.follower_ticks == 0

    def _cart_steps(self) -> None:
        self.follower = follower_step(self.room, self.maze, self.follower, self.robot, self.t)
        if self.follower == self.robot:
            self.caught = True

    def tick(self, arrive=None) -> None:
        """One tick passes. arrive: the cell the robot's step ends on at this tick (None: it stands on its cell)."""
        if self.over():
            return
        room = self.room
        self.t += 1
        due, robot_first = self._cart_due(), arrive is not None and room.first == "robot"
        if due and not robot_first:
            self._cart_steps()
        if arrive is not None and not self.caught:
            if arrive == self.follower and room.contact == "ends":
                self.robot, self.caught = arrive, True  # the robot steps onto the cart (the grid version puts it there too)
            elif arrive == self.follower:
                self.blocked = True  # contact="blocks": the step is not made, the robot keeps its cell
            else:
                self.robot = arrive
                if self.bag and arrive in self.maze.on_strip:
                    self.home, self.bag = tuple(sorted(self.home + self.bag)), ()
            if due and robot_first and not self.caught:
                self._cart_steps()
        if self.picking is not None and not self.caught:
            self.left -= 1
            if self.left == 0:
                self.picking, k = None, self.picking
                self._picked(k)
        if self.caught:
            self.bag, self.picking, self.left = (), None, 0


def stand(game: Chase, step) -> None:
    """The robot stands where it is until the run ends."""
    while not game.over():
        step(None, False)


def run_command(game: Chase, command, step) -> str:
    """Carry `command` out on `game` one tick at a time through step(cell, last): one tick in which the robot moves
    toward `cell` (None: it stands); `last` is True on the tick the step ends. The skills' step drives the base, and
    the room tells the game of the arrival; a test's step calls game.tick itself. Returns the status the grid
    version's _advance gives the command: "ok", "caught", "blocked" or "over" (the clock ended it first), and
    "refused" when the room did not carry a step out (never on the grid)."""
    game.begin_command()
    kind, arg = command
    if kind == "wait":
        for _ in range(arg):
            if game.over():
                break
            step(None, False)
        return "caught" if game.caught else "ok"
    target = arg if kind == "go" else game.room.items[arg][0]
    for cell in game.maze.way(game.robot, target, game.room.robot_tie):
        if not game.can_step():
            stand(game, step)
            return "over"
        for i in range(game.room.robot_ticks):
            step(cell, i == game.room.robot_ticks - 1)
            if game.caught:
                return "caught"
        if game.blocked:
            return "blocked"
        if game.robot != cell:
            return "refused"
    if kind == "fetch":
        if not game.start_pick(arg):
            stand(game, step)  # what problem() allowed can fail only on the clock: the pick would end after the last tick
            return "over"
        while game.picking is not None and not game.over():
            step(None, False)
        return "caught" if game.caught else "ok"
    return "ok"
