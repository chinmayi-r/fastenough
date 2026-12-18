"""The hidden room ("part of the room is hidden", CR's task 15) in the 3D room: the maze's room, floors and cart
(env.py), with eight closed cupboards on the item squares. Display name "hidden room".

The rules are the grid version's (fastenough/design/cupboard_grid.py), played in ticks on the maze's own tick rules
(rules.Chase): a cupboard is an item of a maze room whose bag never fills (cupboard_rooms.as_maze); ("open", k) is a
walk to cupboard k and open_ticks standing, after which the robot sees what it holds and takes nothing; ("take", k)
is the walk (no step if the robot is there) and pick_ticks standing, after which the item is in the bag; ("home",
door) and ("go", junction) are the maze's "go"; "wait" is "wait". A full bag refuses a take and not an opening. An
opening cut short (caught, blocked, out of time) shows nothing. Items count the moment the robot arrives on the strip;
caught means the bag is lost. Score: value on the strip over the value really in the room.

What is drawn: a cupboard is a brown box in the shelf square beside the bay's end (the marked square the bay runs
into, or the first marked square beside the cupboard's cell), with the robot on the bay's end square as the rule
says. Once opened the box goes under the floor and, if the item was inside, the item's blue box stands in its
place until taken. Nothing about a closed cupboard is drawn or shown.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pybullet_helpers.geometry import Pose, set_pose
from pybullet_helpers.utils import create_pybullet_block
from relational_structs import Object, ObjectCentricState, Type

from fastenough.tasks.maze import cupboard_rooms
from fastenough.tasks.maze.cupboard_rooms import CHANCES, RULES, as_maze
from fastenough.tasks.maze.env import TYPE_FEATURES, UNDER, MazeConfig, MazeLab3DEnv, ObjectCentricMazeLab3DEnv
from fastenough.tasks.maze.map import beside
from fastenough.tasks.maze.rules import Chase, run_command
from fastenough.tasks.maze.skills import Result, Session, Skills

CupboardType = Type("Cupboard")
TYPE_FEATURES[CupboardType] = ["x", "y", "seen", "taken"]  # seen: -1 closed, 0 opened and empty, 1 opened and full


class Hidden(Chase):
    """The maze's tick rules with the cupboards' own state: what each has shown, and what has been taken."""

    def __init__(self, room) -> None:
        super().__init__(as_maze(room))
        self.cupboard = room
        self.seen = (None,) * len(room.cupboards)
        self.taken = ()
        self.opening = False  # the pick under way is an opening, not a take

    def state(self) -> tuple:
        """The fields of cupboard_grid.State after the room: (t, robot, follower, seen, bag, home, taken, caught, blocked)."""
        return (self.t, self.robot, self.follower, self.seen, self.bag, self.home, self.taken, self.caught, self.blocked)

    def closed(self) -> list:
        return [k for k, was in enumerate(self.seen) if was is None]

    def inside(self) -> list:
        return [k for k, was in enumerate(self.seen) if was and k not in self.taken]

    def problem(self, command):
        """Why `command` may not be given now, or None when it may (cupboard_grid.problem, word for word)."""
        if self.over():
            return "the run is over"
        if not (isinstance(command, tuple) and len(command) == 2):
            return "a command is a pair such as ('open', 2)"
        (kind, arg), maze = command, self.maze
        if kind == "open":
            return None if arg in self.closed() else "open takes the number of a closed cupboard"
        if kind == "take":
            if arg not in self.inside():
                return "take takes a cupboard that was opened, held its item and still holds it"
            return "the bag is full" if len(self.bag) >= self.cupboard.bag else None
        if kind == "home":
            return None if arg in maze.doors and arg != self.robot else "home takes a door, and not the robot's own cell"
        if kind == "go":
            return None if arg in maze.junctions and arg != self.robot else "go takes a junction, and not the robot's own cell"
        if kind == "wait":
            return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
        return "the commands are open, take, home, go and wait"

    def as_maze_command(self, command) -> tuple:
        """The maze command that plays `command`, and sets whether the standing at its end is an opening."""
        kind, arg = command
        self.opening = kind == "open"
        return ("fetch", arg) if kind in ("open", "take") else ("go", arg) if kind == "home" else command

    def start_pick(self, k: int, ticks: int | None = None) -> bool:
        return super().start_pick(k, self.cupboard.open_ticks if self.opening else self.cupboard.pick_ticks)

    def _picked(self, k: int) -> None:
        if self.opening:  # looking is not picking
            self.seen = self.seen[:k] + (bool(self.cupboard.full[k]),) + self.seen[k + 1:]
        else:
            super()._picked(k)
            self.taken = self.taken + (k,)


@dataclass(frozen=True)
class CupboardConfig:
    """What reset(seed=n) hands to cupboard_rooms.make_room."""
    clock: str = "cart"
    follower_ticks: int = 5
    bag: int = 3
    open_ticks: int = 10
    pick_ticks: int = 10
    chances: tuple = CHANCES
    settings: tuple = ()  # pairs: tie, first, contact, robot_tie, follower_offset


def shelf_beside(maze, cell) -> tuple:
    """The marked square a cupboard on `cell` is drawn in: the one the bay runs into (opposite the way out), or
    the first marked square beside the cell, north first."""
    marks = [c for _, c in beside(cell) if c not in maze.walk]
    out = [c for _, c in beside(cell) if c in maze.walk]
    if len(out) == 1:
        opposite = (2 * cell[0] - out[0][0], 2 * cell[1] - out[0][1])
        if opposite in marks:
            return opposite
    return marks[0]


class ObjectCentricCupboardLab3DEnv(ObjectCentricMazeLab3DEnv):
    """The maze room with cupboards in place of items."""

    def __init__(self, num_cubes: int = 0, cupboard_config: CupboardConfig = CupboardConfig(), **kwargs) -> None:
        cc = cupboard_config
        maze = MazeConfig(cc.follower_ticks, 0, cc.bag, cc.clock == "cart", cc.settings)
        super().__init__(num_cubes=num_cubes, maze_config=maze, **kwargs)
        self.cc = cc
        self._door_ids = [create_pybullet_block((0.45, 0.3, 0.15, 1.0), (0.08, 0.08, 0.2), self.physics_client_id) for _ in self._item_ids]
        self._cupboard_objs = [Object(f"cupboard_{k:02d}", CupboardType) for k in range(len(self._item_ids))]

    def make_game(self, number: int) -> tuple:
        cc = self.cc
        room = cupboard_rooms.make_room(number, cc.clock, None, cc.bag, cc.follower_ticks, cc.open_ticks, cc.pick_ticks,
                                        cc.chances, **dict(cc.settings))
        game = Hidden(room)
        return game.room, game

    def score(self) -> float:
        room = self.game.cupboard
        return sum(room.cupboards[k][1] for k in self.game.home) / sum(v for k, (_, v, _) in room.cupboards.items() if room.full[k])

    def _show_items(self) -> None:
        """A closed cupboard is a standing box; opened, it goes under and its item (if any) stands until taken."""
        game, cid = self.game, self.physics_client_id
        for k, (door, item) in enumerate(zip(self._door_ids, self._item_ids)):
            x, y = self.plan.centre(shelf_beside(self.room.maze, self.room.items[k][0]))
            set_pose(door, Pose((x, y, 0.2 if game.seen[k] is None else UNDER)), cid)
            set_pose(item, Pose((x, y, 0.05 if game.seen[k] and k not in game.taken else UNDER)), cid)

    def _get_obs(self):
        obs, game = super()._get_obs(), self.game
        for k, obj in enumerate(self._cupboard_objs):
            x, y = self.plan.centre(self.room.items[k][0])
            obs.data[obj] = np.array([x, y, -1 if game.seen[k] is None else int(game.seen[k]), k in game.taken], dtype=float)
        return obs

    def _set_object_states(self, obs) -> None:
        super()._set_object_states(obs)
        rows = [obs.data[obj] for obj in self._cupboard_objs]
        self.game.seen = tuple(None if r[2] < -0.5 else r[2] > 0.5 for r in rows)
        self.game.taken = tuple(k for k, r in enumerate(rows) if r[3] > 0.5)
        self._show_items()


class CupboardLab3DEnv(MazeLab3DEnv):
    """gymnasium wrapper of the hidden room."""

    def __init__(self, num_cubes: int = 0, cupboard_config: CupboardConfig = CupboardConfig(), **kwargs) -> None:
        super(MazeLab3DEnv, self).__init__(num_cubes=num_cubes, cupboard_config=cupboard_config, **kwargs)  # pylint: disable=bad-super-call

    def _create_object_centric_env(self, *args, **kwargs) -> ObjectCentricCupboardLab3DEnv:
        return ObjectCentricCupboardLab3DEnv(*args, **kwargs)

    def _get_constant_object_names(self, exemplar_state: ObjectCentricState) -> list[str]:
        return super()._get_constant_object_names(exemplar_state) + sorted(o.name for o in exemplar_state if o.type == CupboardType)

    def _create_env_markdown_description(self) -> str:
        return ("The maze room with eight closed cupboards on the shelf places. Yesterday's list says what each held; some "
                "zones were emptied overnight. A cupboard shows its content once opened; the robot carries what it finds to the strip.")


class CupboardSkills(Skills):
    """The hidden room's commands (open, take, home, go, wait) and the grid version's observation (cupboard_grid.observe)."""

    def do(self, command) -> Result:
        why = self.game.problem(command)
        if why:
            raise ValueError(f"{command!r}: {why}")
        since = self.ticks
        status = run_command(self.game, self.game.as_maze_command(command), self._toward)
        return Result(self.ticks - since, status == "ok", status)

    def observe(self) -> dict:
        game, room, maze, zones = self.game, self.game.cupboard, self.room.maze, {}
        for k, (_, _, zone) in sorted(room.cupboards.items()):
            zones.setdefault(zone, []).append(k)
        return {"tick": game.t, "run_ticks": room.run_ticks, "clock": room.clock, "robot": game.robot, "follower": game.follower,
                "blocked": game.blocked, "bag": {k: room.cupboards[k][1] for k in game.bag}, "bag_size": room.bag,
                "banked": sum(room.cupboards[k][1] for k in game.home),
                "list": {k: room.cupboards[k][:2] for k in sorted(room.cupboards)}, "zones": zones,
                "chances": room.chances, "opened": {k: was for k, was in enumerate(game.seen) if was is not None},
                "inside": game.inside(), "map": room.rows, "doors": list(maze.doors), "junctions": list(maze.junctions),
                "rules": {name: getattr(room, name) for name in RULES}}


class CupboardSession(Session):
    """The view from outside: observe, the menu (cupboard_players.options), do."""

    def menu(self, obs: dict | None = None) -> list:
        obs = obs or self.observe()
        out = [("open", k) for k in obs["list"] if k not in obs["opened"]]
        if len(obs["bag"]) < obs["bag_size"]:
            out += [("take", k) for k in obs["inside"]]
        out += [("home", door) for door in obs["doors"] if door != obs["robot"]]
        return out + [("go", cell) for cell in obs["junctions"] if cell != obs["robot"]] + [("wait", 10)]

    def check(self, command) -> str:
        try:
            kind, arg = command
            return self.skills.game.problem((kind, tuple(arg) if kind in ("home", "go") else arg)) or ""
        except (TypeError, ValueError):
            return "a command is a pair such as ('open', 2)"

    def do(self, command) -> Result:
        reason = self.check(command)
        if reason:
            result = Result(self.skills.do(("wait", 1)).ticks if not self.skills.game.over() else 0, False, "illegal: " + reason)
        else:
            kind, arg = command
            result = self.skills.do((kind, tuple(arg) if kind in ("home", "go") else arg))
        self.history.append((command, result))
        return result
