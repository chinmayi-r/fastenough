"""Skills: what a robot in the maze room can be told to do, what an agent sees, and the menu. Every agent acts through these.

The commands are the grid version's three (fastenough/design/maze_grid.py), each a pair, and a command runs to its
end: ("go", cell) walks the shortest way to a junction or a door; ("fetch", k) walks to item k and picks it;
("wait", n) stands n ticks. A skill steps the env once per tick (rules.run_command drives the ticks; `_toward` moves
the base one tick toward the next square at 0.05 m a tick, as the fire room's _drive does), so nothing is free:
a square costs 4 ticks, a pick 10. Result(ticks, done, reason): reason is the status the grid version gives the
command ("ok", "caught", "blocked", "over"), or "refused" if the room did not carry a step out.

`observe()` is the grid version's observation, key for key (maze_grid.observe), so that every player written for
the grid version (fastenough/design/maze_players.py, maze_search.py, maze_fast_cart.py) plays in the 3D room
unchanged. `Session` is the view from outside: observe, the menu, do; an illegal command costs one tick there.
Neither has a text for a language model: the grid version has none either.
"""

from __future__ import annotations

import time
from typing import NamedTuple

import numpy as np

from fastenough.tasks.maze.rooms import RULES
from fastenough.tasks.maze.rules import run_command


class Result(NamedTuple):
    ticks: int  # env steps the command used
    done: bool  # it ran to its end
    reason: str  # "ok", "caught", "blocked", "over", "refused", or "illegal: ..." (Session only)


class Skills:
    """Wraps one MazeLab3DEnv. Call env.reset first, then start(); skills step the env themselves."""

    def __init__(self, env) -> None:
        self.env = env
        self.inner = env.unwrapped._object_centric_env  # pylint: disable=protected-access
        self.start()

    def start(self) -> None:
        """Call after every env.reset."""
        self.over, self.ticks, self.info = False, 0, {}
        self.sim_seconds = 0.0  # wall-clock time spent inside env.step, so a runner can tell thinking from simulating

    @property
    def game(self):
        return self.inner.game

    @property
    def room(self):
        return self.inner.room

    def cell(self) -> tuple:
        """The robot's square by the rules: the one it is leaving until the last tick of a step."""
        return self.game.robot

    def _step(self, dx: float = 0.0, dy: float = 0.0, gripper: float = 0.0) -> None:
        action = np.zeros(11, dtype=np.float32)
        action[0], action[1], action[-1] = dx, dy, gripper
        began = time.perf_counter()
        *_, terminated, truncated, self.info = self.env.step(action)
        self.sim_seconds += time.perf_counter() - began
        self.ticks += 1
        self.over = terminated or truncated

    def _toward(self, cell, last: bool) -> None:  # pylint: disable=unused-argument
        """One tick: drive the base toward the centre of `cell` (None: stand). The room tells the rules of the arrival."""
        if cell is None:
            self._step()
            return
        tx, ty = self.inner.plan.centre(cell)
        pose, step = self.inner.robot.base.get_pose(), self.inner.mc.max_base_step
        self._step(float(np.clip(tx - pose.x, -step, step)), float(np.clip(ty - pose.y, -step, step)))

    def do(self, command) -> Result:
        """Carry out one command. A command the rules refuse raises ValueError, as the grid version's `do` does."""
        why = self.game.problem(command)
        if why:
            raise ValueError(f"{command!r}: {why}")
        since = self.ticks
        status = run_command(self.game, command, self._toward)  # a fetch's pick starts in the rules; the robot stands
        return Result(self.ticks - since, status == "ok", status)

    def go(self, cell) -> Result:
        return self.do(("go", tuple(cell)))

    def fetch(self, k: int) -> Result:
        return self.do(("fetch", k))

    def wait(self, ticks: int = 1) -> Result:
        return self.do(("wait", ticks))

    # what an agent may look at

    def observe(self) -> dict:
        """maze_grid.observe, key for key, from the rules in the room."""
        game, room, maze = self.game, self.room, self.room.maze
        return {"tick": game.t, "run_ticks": room.run_ticks, "robot": game.robot, "follower": game.follower, "blocked": game.blocked,
                "bag": {k: room.items[k][1] for k in game.bag}, "bag_size": room.bag,
                "banked": sum(room.items[k][1] for k in game.home),
                "items": {k: room.items[k][:2] for k in game.on_floor()},
                "calls_left": sum(1 for item in room.items.values() if item[2] > game.t),
                "map": room.rows, "shelves": list(maze.shelves), "doors": list(maze.doors),
                "junctions": list(maze.junctions), "rules": {name: getattr(room, name) for name in RULES}}

    def score(self) -> float:
        return self.inner.score()


class Session:
    """One run, seen from outside. Make a new one after every env.reset (and call skills.start())."""

    def __init__(self, skills: Skills) -> None:
        self.skills = skills
        self.history: list = []  # (command, Result), oldest first

    def observe(self) -> dict:
        return self.skills.observe()

    def menu(self, obs: dict | None = None) -> list:
        """The commands that may be given now: fetch each item on the floor, most valuable first, if the bag has room;
        go to each junction and door but the robot's own square; wait 10 ticks. (random_play draws from these.)"""
        obs = obs or self.observe()
        fetches = sorted(obs["items"], key=lambda k: (-obs["items"][k][1], k)) if len(obs["bag"]) < obs["bag_size"] else []
        return ([("fetch", k) for k in fetches] + [("go", cell) for cell in obs["junctions"] + obs["doors"] if cell != obs["robot"]]
                + [("wait", 10)])

    def check(self, command) -> str:
        """"" if the command may be given, else the reason it is illegal."""
        try:
            kind, arg = command
            arg = tuple(arg) if kind == "go" else arg
            return self.skills.game.problem((kind, arg)) or ""
        except (TypeError, ValueError):
            return "a command is a pair such as ('go', (2, 1))"

    def do(self, command) -> Result:
        """Carry out one command through the skills. Illegal: one tick is spent and nothing else happens."""
        reason = self.check(command)
        if reason:
            result = Result(self.skills.wait(1).ticks if not self.skills.game.over() else 0, False, "illegal: " + reason)
        else:
            kind, arg = command
            result = self.skills.do((kind, tuple(arg) if kind == "go" else arg))
        self.history.append((command, result))
        return result
