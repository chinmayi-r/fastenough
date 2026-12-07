"""The fire room's tasks without the simulator: the grid version of fire, alarm, glass, wind, flood, people and
extinguisher (llm_notes/DESIGN.md, chunk 18).

The rule files (fire.py, items.py, alarm.py, glass.py, wind.py, flood.py, people.py, extinguisher.py) know only cells
and ticks. The simulator does two things more: it moves the base, and it stops the base at walls. A Room is the
simulator's own inner env (env.ObjectCentricFireLab3DEnv) with that part swapped for a point that moves at most
max_base_step a tick. Nothing of the env is copied: Room inherits its reset and its step, and the class Point sits
between the env and kinder, so the env's `super().step(action)` moves the point and never reaches pybullet.

Skills, Session, every fast rule of run_tasks.py and the oracle reach the simulator only through env.reset, env.step
and the base's pose, so they run on a Room unchanged. The timed task has its own board (timed_grid.py), not this one.

What is not the simulator's: the robot is a point, so a move is refused only if it leaves the floor grid or enters a
blocked cell (Skills never tries either), or if the alarm's door is shut and the base would touch it. That last rule
is the simulator's, measured there on Dec 1 (A124): the base is 0.55 m deep. Until Dec 2 the door shut as soon as the
base's centre had left the doorway's cells, so it shut on the back half of a robot walking out and held it for the
rest of the episode. Liane's fix (a5bc393) makes the door wait for the whole base, so on this code the rule never
fires in play; it stays because it is what the simulator does to a base that touches the shut door.
Room(trap=False) leaves it out. test_rooms_grid.py holds a Room to the simulator's stored rows.

Run:  python -m fastenough.design.rooms_grid --task alarm --agents random reflex reflex_alarm --rooms 50 --out alarm.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from pybullet_helpers.geometry import SE2Pose

from fastenough.research.fire import run_tasks
from fastenough.tasks.fire import gate
from fastenough.tasks.fire.alarm import Alarm
from fastenough.tasks.fire.env import TASKS, ObjectCentricFireLab3DEnv, level_config
from fastenough.tasks.fire.extinguisher import Extinguisher
from fastenough.tasks.fire.fire import BLOCKED, FireGrid
from fastenough.tasks.fire.flood import Flood
from fastenough.tasks.fire.glass import Glass
from fastenough.tasks.fire.items import Items
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.wind import Wind

from kinder.envs.kinematic3d.prpl3d import ObjectCentricPrplLab3DEnv, PrplLab3DEnvConfig

HOME = PrplLab3DEnvConfig.robot_base_home_pose  # (0.3, 0.0): on the line between two columns of cells
HALF_DEPTH = 0.275  # half the base, along y. Probed in the simulator: beside the shut door it collides at y = -0.03, not at -0.02


class Base:
    """The robot as a point. Skills and the env read it through get_pose()."""

    def __init__(self) -> None:
        self.pose = SE2Pose(HOME.x, HOME.y, HOME.rot)

    def get_pose(self) -> SE2Pose:
        return self.pose


class Point(ObjectCentricPrplLab3DEnv):
    """What kinder does for the env, without kinder: move the base, refuse a move into something solid."""

    def reset(self, *, seed=None, options=None):  # pylint: disable=unused-argument
        self._reset_objects()
        return None, {}

    def _reset_objects(self) -> None:
        self.robot.base.pose = SE2Pose(HOME.x, HOME.y, HOME.rot)

    def step(self, action):
        move = np.clip(action[:3], -self.fl.max_base_step, self.fl.max_base_step)  # base_env.py:523, the same clip
        now = self.robot.base.pose
        nxt = now + SE2Pose(move[0], move[1], 0.0)  # base_env.py:563
        cell = self.fire.cell_of(nxt.x, nxt.y)
        y0, y1 = self.fl.door[2], self.fl.door[3]
        at_door = self.door_closed and self.trap and y0 - HALF_DEPTH < nxt.y < y1 + HALF_DEPTH  # the wall is whole now
        if cell is not None and self.fire.state[cell] != BLOCKED and not at_door:
            self.robot.base.pose = nxt


class Room(ObjectCentricFireLab3DEnv, Point):
    """One task's room. reset(seed=room), then step(action): the env's own code, on a point robot."""

    def __init__(self, task: str = "fire", num_items: int | None = None, firelab_config=None, trap: bool = True) -> None:  # pylint: disable=super-init-not-called
        self.trap = trap  # the shut door holds a base it has shut on, as in the simulator
        fl = firelab_config if firelab_config is not None else level_config(2, num_items, None, task)
        assert fl.level == 2 and fl.timed is None, "level 2 tasks other than the timed task"
        on = [t for t, rules in (("alarm", fl.alarm), ("glass", fl.glass), ("wind", fl.wind), ("flood", fl.flood),
                                 ("people", fl.people), ("extinguisher", fl.extinguisher)) if rules is not None]
        self.fl, self.task = fl, "+".join(on) if on else "fire"
        self.config = SimpleNamespace(robot_base_home_pose=HOME)
        self.robot = SimpleNamespace(base=Base())
        self.fire = FireGrid(fl.grid)
        for box in gate.FURNITURE + tuple(fl.partitions):  # the cells the simulator blocks (test_rooms_grid.py)
            self.fire.block_box(*box)
        self._seed, self.room, self._health, self._tick = None, None, fl.health, 0
        self.items, self.timed = Items(fl.items), None
        self.alarm = Alarm(fl.alarm) if fl.alarm else None
        self.door_closed = False
        self.door_cells, self.door_keep_out = self._door_cells()
        self.glass = Glass(fl.glass) if fl.glass else None
        self.wind = Wind(fl.wind) if fl.wind else None
        self.flood = Flood(fl.flood, self.fire.config.shape) if fl.flood else None
        self.extinguisher = Extinguisher(fl.extinguisher) if fl.extinguisher else None
        self._object_centric_env = self  # what Skills asks the gymnasium wrapper for

    unwrapped = property(lambda self: self)

    def _show_items(self) -> None:
        """Nothing to draw."""

    def _show_door_and_glass(self) -> None:
        """Nothing to draw."""

    def _get_obs(self):
        return None  # Skills reads the room's objects, never the state vector

    def close(self) -> None:
        """Nothing to shut."""


def play(task: str, room: int, agent: str, world: tuple | None = None) -> dict:
    """One episode of a run_tasks agent on the board. Returns run_tasks.play's row."""
    env, skills = world or make(task)
    return run_tasks.play(env, skills, task, room, agent)


def make(task: str, **kwargs) -> tuple:
    env = Room(task, **kwargs)
    env.reset(seed=0)
    return env, Skills(env)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="fire", choices=[t for t in TASKS if t != "timed"])
    ap.add_argument("--agents", nargs="+", default=["random", "reflex"])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    world = make(args.task)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=run_tasks.COLUMNS)
        writer.writeheader()
        for room in range(args.first, args.first + args.rooms):
            for agent in args.agents:
                writer.writerow({"setting": "board", **play(args.task, room, agent, world)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
