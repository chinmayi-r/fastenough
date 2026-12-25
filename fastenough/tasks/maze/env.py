"""The follower in the maze in the 3D room: kinder's PrplLab3D room with the maze's rules (rules.py) under the floor.

Two classes mirror the fire room (fastenough/tasks/fire/env.py): ObjectCentricMazeLab3DEnv is the inner env with
object-centric states, MazeLab3DEnv the gymnasium wrapper. One env step is one tick. The room moves the base and
reverts a move that would put the base's centre on a shelf square or off the board; everything else is squares and
ticks in a rules.Chase, which the room drives and draws:

  - A square is 0.2 m (the lab floor's cell), so a square is walked in 4 ticks at 0.05 m a tick, as in the fire room.
    Cell (0, 0) of a drawing is the lab floor's column 0, row 12 (x = -1.4, y = 1.0): every drawing (up to 15 by 13
    squares, fastenough/tasks/maze/rooms.py) then lies on the lab floor and its walked squares on cells the base may
    stand on (rows 1 to 11 of a drawing are y = 0.8 down to -1.2; the lab's cabinets start at y = 1.18).
  - A shelf (#) is a MARKED STRIP of floor: a flat grey mark, no solid body. The base's centre may not enter it; a
    move that would is reverted, as a move off the board is (the fire room's fence). Decided Dec 18, 2026: "A marked
    strip is fine". The base is wider than an aisle, so in the picture it hangs over the marks.
  - The cart is a box the room moves from square centre to square centre at the ticks the rules say (one square per
    follower_ticks); contact is judged by squares, as on the grid version, not by bodies touching.
  - An item is a box on its shelf place from the tick it is called; the pick is "magic": the gripper's "close" with
    the base on the item's square starts it, the robot stands pick_ticks, and the box goes under the floor.
  - The safe strip (S) is drawn as flat green marks. Items count the moment the robot arrives on a strip square.
  - The run ends on contact (terminated) or at run_ticks (truncated). Score: value on the strip over the value of
    all the room's items, as maze_grid.score.
reset(seed=n) plays room n of rooms.make_room with the settings in MazeConfig; with no seed, room 0.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np
from pybullet_helpers.geometry import Pose, SE2Pose, set_pose
from pybullet_helpers.utils import create_pybullet_block
from relational_structs import Object, ObjectCentricState, Type

from kinder.envs.kinematic3d.object_types import Kinematic3DEnvTypeFeatures
from kinder.envs.kinematic3d.prpl3d import (
    ObjectCentricPrplLab3DEnv,
    PrplLab3DEnv,
    PrplLab3DEnvConfig,
    PrplLab3DObjectCentricState,
)
from fastenough.tasks.grid3d.plan import Plan, from_drawing
from fastenough.tasks.maze import rooms
from fastenough.tasks.maze.rules import Chase

SQUARE = 0.2  # metres: the lab floor's cell (fastenough/tasks/fire/fire.py)
ORIGIN = (-1.4, 1.0)  # the centre of cell (0, 0) of every drawing, in metres
LAB_FLOOR = (-1.5, 1.7, -1.5, 1.5)  # the lab floor's bounds (fire.py), the fence
UNDER = -1.0  # z of a box that is not to be seen
FLOOR, BAG, STRIP, UNCALLED = 0, 1, 2, 3  # an item's "where"

CartType, MazeItemType, MazeStatusType = Type("Cart"), Type("MazeItem"), Type("MazeStatus")
TYPE_FEATURES: dict = dict(Kinematic3DEnvTypeFeatures)
TYPE_FEATURES[CartType] = ["x", "y"]  # the cart's square's centre; (0, 0) and under the floor with no cart
TYPE_FEATURES[MazeItemType] = ["x", "y", "value", "called", "where"]  # called: the tick it appears; where: FLOOR, BAG, STRIP, UNCALLED
TYPE_FEATURES[MazeStatusType] = ["tick", "robot_x", "robot_y", "caught", "blocked", "picking", "pick_left"]  # robot_x, robot_y: the rules' cell for the robot


def plan_of(rows) -> Plan:
    """The floor plan of a drawing on the lab floor: aisles, shelf places and the strip are walked; # is marked."""
    return from_drawing(rows, SQUARE, origin=ORIGIN)


@dataclass(frozen=True)
class MazeConfig:
    """What reset(seed=n) hands to rooms.make_room, and the base's speed."""
    follower_ticks: int = 6
    called: int = 4
    bag: int = 3
    follower: bool = True
    settings: tuple = ()  # pairs such as (("tie", "NESW"),): tie, first, contact, robot_tie, follower_offset
    max_base_step: float = 0.05  # metres a tick; 4 ticks a square (the fire room's speed)


class MazeLabObjectCentricState(PrplLab3DObjectCentricState):
    """kinder's lab state plus the maze's objects."""


class ObjectCentricMazeLab3DEnv(ObjectCentricPrplLab3DEnv):
    """The lab room, a drawing's marks on its floor, a cart, eight items, and the rules in squares and ticks."""

    def __init__(self, num_cubes: int = 0, maze_config: MazeConfig = MazeConfig(),
                 config: PrplLab3DEnvConfig = PrplLab3DEnvConfig(), **kwargs) -> None:
        config = dataclasses.replace(config, max_action_mag=maze_config.max_base_step, check_base_collisions=True)
        super().__init__(num_cubes=num_cubes, config=config, **kwargs)
        self.mc = maze_config
        self.room_number: int | None = None
        self.room = self.game = self.plan = None
        cid = self.physics_client_id
        self._cart_id = create_pybullet_block((0.5, 0.5, 0.55, 1.0), (0.08, 0.08, 0.15), cid)
        self._item_ids = [create_pybullet_block((0.1, 0.3, 0.9, 1.0), (0.05, 0.05, 0.05), cid) for _ in rooms.VALUES]
        shelves = max(sum(row.count("#") for row in rows) for rows in rooms.LAYOUTS.values())
        strip = max(sum(row.count("S") for row in rows) for rows in rooms.LAYOUTS.values())
        self._shelf_ids = [create_pybullet_block((0.35, 0.35, 0.35, 1.0), (0.1, 0.1, 0.004), cid) for _ in range(shelves)]
        self._strip_ids = [create_pybullet_block((0.2, 0.7, 0.3, 1.0), (0.1, 0.1, 0.003), cid) for _ in range(strip)]
        self._item_objs = [Object(f"item_{k:02d}", MazeItemType) for k in range(len(rooms.VALUES))]
        self._cart_obj, self._status = Object("cart", CartType), Object("status", MazeStatusType)
        self._banked = 0.0

    def make_room(self, number: int):
        mc = self.mc
        return rooms.make_room(number, None, mc.bag, mc.called, mc.follower_ticks, 1, mc.follower, **dict(mc.settings))

    # kinder hooks

    @property
    def state_cls(self):
        return MazeLabObjectCentricState

    @property
    def type_features(self) -> dict:
        return TYPE_FEATURES

    def goal_reached(self) -> bool:
        return False

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        self.room_number = 0 if seed is None else seed
        return super().reset(seed=seed, options=options)

    def make_game(self, number: int) -> tuple:
        """(the maze room, its rules in ticks) for room `number`. The hidden room hangs its cupboards on this."""
        room = self.make_room(number)
        return room, Chase(room)

    def _reset_objects(self) -> None:
        self.room, self.game = self.make_game(self.room_number)
        self.plan = plan_of(self.room.rows)
        self.robot.set_base(SE2Pose(*self.plan.centre(self.room.robot), np.pi / 2))
        self._banked = 0.0
        self._show_marks()
        self._show_pieces()

    def _show_marks(self) -> None:
        """A flat grey mark on every shelf square and a flat green one on every strip square; spare marks go under."""
        cid, marks = self.physics_client_id, {(x, y): ch for y, row in enumerate(self.room.rows) for x, ch in enumerate(row)}
        for letter, ids, z in (("#", self._shelf_ids, 0.004), ("S", self._strip_ids, 0.003)):
            cells = sorted(c for c, ch in marks.items() if ch == letter)
            for n, body in enumerate(ids):
                x, y = self.plan.centre(cells[n]) if n < len(cells) else (0.0, 0.0)
                set_pose(body, Pose((x, y, z if n < len(cells) else UNDER)), cid)

    def _show_pieces(self) -> None:
        """The cart's box on its square; each called item's box on its shelf place until picked."""
        cid, game = self.physics_client_id, self.game
        x, y = self.plan.centre(game.follower) if game.follower is not None else (0.0, 0.0)
        set_pose(self._cart_id, Pose((x, y, 0.15 if game.follower is not None else UNDER)), cid)
        self._show_items()

    def _show_items(self) -> None:
        on_floor = self.game.on_floor()
        for k, body in enumerate(self._item_ids):
            x, y = self.plan.centre(self.room.items[k][0])
            set_pose(body, Pose((x, y, 0.05 if k in on_floor else UNDER)), self.physics_client_id)

    def _robot_or_held_object_collision_exists(self) -> bool:
        """kinder reverts a move when this is true. Added: the base's centre on a marked shelf square or off the
        board (the fence). The marks themselves are no bodies: the lab's own furniture is the only solid thing."""
        pose = self.robot.base.get_pose()
        return self.plan.cell_of(pose.x, pose.y) not in self.plan.walk or super()._robot_or_held_object_collision_exists()

    def where(self, k: int) -> int:
        game = self.game
        return BAG if k in game.bag else STRIP if k in game.home else UNCALLED if self.room.items[k][2] > game.t else FLOOR

    def score(self) -> float:
        return sum(self.room.items[k][1] for k in self.game.home) / sum(item[1] for item in self.room.items.values())

    def step(self, action):
        game, room = self.game, self.room
        if action[-1] < -0.5 and game.picking is None:  # gripper "close": the magic pick of the item on this square
            for k in game.on_floor():
                if room.items[k][0] == game.robot and game.start_pick(k):
                    break
        if game.picking is not None:
            action = np.zeros_like(action)  # the robot stands while it picks
        super().step(action)  # moves the base, or reverts the move; its obs and reward are discarded
        pose = self.robot.base.get_pose()
        cell = self.plan.cell_of(pose.x, pose.y)
        cx, cy = self.plan.centre(cell)
        arrive = cell if cell != game.robot and abs(pose.x - cx) < 1e-6 and abs(pose.y - cy) < 1e-6 else None
        game.tick(arrive)
        if game.blocked and arrive is not None:  # contact="blocks": the step was not made, so the base stands back
            self.robot.set_base(SE2Pose(*self.plan.centre(game.robot), np.pi / 2))
        self._show_pieces()
        banked = sum(room.items[k][1] for k in game.home)
        reward, self._banked = banked - self._banked, banked
        info = {"tick": game.t, "robot": game.robot, "follower": game.follower, "caught": game.caught, "blocked": game.blocked,
                "bag": game.bag, "banked": banked, "score": self.score(), "picking": game.picking, "pick_left": game.left}
        return self._get_obs(), reward, game.caught, game.t >= room.run_ticks, info

    def _get_obs(self) -> MazeLabObjectCentricState:
        data, game, room = dict(super()._get_obs().data), self.game, self.room
        x, y = self.plan.centre(game.follower) if game.follower is not None else (0.0, 0.0)
        data[self._cart_obj] = np.array([x, y], dtype=float)
        for k, obj in enumerate(self._item_objs):
            cell, value, called = room.items[k]
            data[obj] = np.array([*self.plan.centre(cell), value, called, self.where(k)], dtype=float)
        rx, ry = self.plan.centre(game.robot)
        data[self._status] = np.array([game.t, rx, ry, game.caught, game.blocked, -1 if game.picking is None else game.picking, game.left], dtype=float)
        return MazeLabObjectCentricState(data, TYPE_FEATURES)

    def _set_object_states(self, obs) -> None:
        super()._set_object_states(obs)
        game, room = self.game, self.room
        tick, rx, ry, caught, blocked, picking, left = (float(v) for v in obs.data[self._status])
        game.t, game.robot, game.caught, game.blocked = int(round(tick)), self.plan.cell_of(rx, ry), caught > 0.5, blocked > 0.5
        game.picking, game.left = (None if picking < 0 else int(round(picking))), int(round(left))
        if room.follower is not None:
            game.follower = self.plan.cell_of(*(float(v) for v in obs.data[self._cart_obj]))
        where = {k: int(round(obs.data[obj][4])) for k, obj in enumerate(self._item_objs)}
        game.bag = tuple(sorted(k for k, w in where.items() if w == BAG))
        game.home = tuple(sorted(k for k, w in where.items() if w == STRIP))
        self._banked = sum(room.items[k][1] for k in game.home)
        self._show_pieces()


class MazeLab3DEnv(PrplLab3DEnv):
    """gymnasium wrapper: flat vectors over a fixed object list (robot, lab, items, cart, status)."""

    def __init__(self, num_cubes: int = 0, maze_config: MazeConfig = MazeConfig(), **kwargs) -> None:
        super().__init__(num_cubes=num_cubes, maze_config=maze_config, **kwargs)

    def _create_object_centric_env(self, *args, **kwargs) -> ObjectCentricMazeLab3DEnv:
        return ObjectCentricMazeLab3DEnv(*args, **kwargs)

    def _get_constant_object_names(self, exemplar_state: ObjectCentricState) -> list[str]:
        names = super()._get_constant_object_names(exemplar_state)
        return names + sorted(o.name for o in exemplar_state if o.type == MazeItemType) + ["cart", "status"]

    def _create_env_markdown_description(self) -> str:
        return ("The PRPL lab room with a maze of one-square aisles marked on its floor. A robot fetches items from the shelf "
                "places and carries them to the safe strip while a cart follows it; cart and robot on one square end the run.")

    def _create_variant_specific_description(self) -> str:
        mc = self._object_centric_env.mc
        return f"Cart at {mc.follower_ticks} ticks a square, {mc.called} of 8 items called during the run, bag {mc.bag}."

    def _create_reward_markdown_description(self) -> str:
        return "Reward is the value that reached the strip this tick. Score = value on the strip / value of all items."
