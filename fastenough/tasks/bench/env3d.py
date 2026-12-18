"""The falling object in the 3D room: kinder's PrplLab3D room with the task's board laid on its floor (Dec 18, 2026).

The rules are in rules.py (Bench), one tick at a time, read from rooms.Room; this file moves the robot and draws things,
as fastenough/tasks/fire/env.py does: one env step is one tick, the base moves at most STEP metres a tick (4 ticks a
square), kinder takes a move back when the base then touches a solid body or when the fence says so, the gripper
"close" starts a grab or a pick, "open" puts the bag down. `reset(seed=n)` builds rooms.make_room(n, **settings).

What stands where (CR, Dec 18: an inner wall is a MARKED STRIP of floor the robot's centre may not enter, with no
solid body; squares stay 0.2 m; so rooms.py, rules.py and every stored grid score stay as they are):
  - the board: cell (0, 0) of the drawing at ORIGIN, rows downward along -y (fastenough/tasks/grid3d/plan.py); the
    robot walks columns 0 to 12 and rows 1 to 6, 2.6 m by 1.2 m, inside the lab floor and clear of the lab's cabinets
  - the fence: a move whose end puts the base's CENTRE on a square that is not a floor square of the room is refused:
    one rule for the board's edge (the fire room's fence) and for the marked strips
  - the bench: one solid box along the bench squares (columns 1 to 12), one square further back than the drawing, so
    the centre of a row-1 square is 0.3 m from its front (the base is 0.55 m deep); a flask stands on it over its
    column, 0.4 m from that centre. BENCH_HEIGHT is 0.3 m: the folded arm reaches 0.06 m past the base's front from
    0.39 m up, so a taller solid bench would be touched by the arm. To review.
  - a flask is a box that rocks while it wobbles and is under the floor once taken or gone; a plain item is a blue
    box on its square; the safe strip is pale green, a marked strip dark. Contact and standing are judged by squares,
    exactly as the grid version does; bodies may overlap in the picture.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pybullet as p
from gymnasium.envs.registration import register, registry
from pybullet_helpers.geometry import Pose, SE2Pose, set_pose
from pybullet_helpers.utils import create_pybullet_block
from relational_structs import Object, ObjectCentricState, Type

from kinder.envs.kinematic3d.object_types import Kinematic3DEnvTypeFeatures
from kinder.envs.kinematic3d.prpl3d import ObjectCentricPrplLab3DEnv, PrplLab3DEnv, PrplLab3DEnvConfig, PrplLab3DObjectCentricState
from fastenough.tasks.bench.rooms import BAG, FLASK, GONE, RUINED, SAVED, THERE, WASTED, make_room
from fastenough.tasks.bench.rules import Bench
from fastenough.tasks.grid3d.plan import Plan, from_floor

SQUARE = 0.2  # metres: the fire room's cell, so that 4 ticks a square is today's speed
STEP = 0.05  # metres a tick (0.5 m/s), the fire room's max_base_step
ORIGIN = (-1.3, 0.8)  # the centre of cell (0, 0) of the drawing, in metres on the lab floor
BENCH_HEIGHT = 0.3
PLACES = (THERE, BAG, RUINED, SAVED, GONE, WASTED)  # an item's "where" in the state vector is its index here
ENV_ID = "fastenough/Bench3D-v0"
ItemType, StatusType = Type("BenchItem"), Type("BenchStatus")
FEATURES: dict = dict(Kinematic3DEnvTypeFeatures)
FEATURES[ItemType] = ["x", "y", "value", "where"]  # x, y: where the item is drawn while it is there
FEATURES[StatusType] = ["tick", "job", "job_left", "began", "caught"]  # job: the item being taken, -1 for none


def floor_plan(room) -> Plan:
    """The room's squares on the lab floor: the floor squares to stand on, the inner walls as the wall squares."""
    return from_floor(room.floor, room.size, SQUARE, origin=ORIGIN, rim=False)


class ObjectCentricBenchLab3DEnv(ObjectCentricPrplLab3DEnv):
    """The lab room with the bench task's board, bench, flasks and items. `settings` go to rooms.make_room."""

    def __init__(self, num_cubes: int = 0, config: PrplLab3DEnvConfig = PrplLab3DEnvConfig(), settings: dict | None = None,
                 **kwargs) -> None:
        config = dataclasses.replace(config, max_action_mag=STEP, check_base_collisions=True)
        super().__init__(num_cubes=0, config=config, **kwargs)
        self.settings = dict(settings or {})
        self._seed: int | None = None
        self.room = make_room(0, **self.settings)  # replaced at every reset; this one fixes the number of items
        self.plan, self.bench = floor_plan(self.room), Bench(self.room)
        self._status = Object("status", StatusType)
        self._item_objs = [Object(f"item_{k:02d}", ItemType) for k in range(len(self.room.items))]
        cid, flask, plain = self.physics_client_id, (0.85, 0.9, 0.95, 1.0), (0.1, 0.3, 0.9, 1.0)
        self._item_ids = [create_pybullet_block(flask if it.kind == FLASK else plain, (0.03, 0.03, 0.06) if it.kind == FLASK
                                                else (0.05, 0.05, 0.05), cid) for it in self.room.items]
        self._bench_id: int | None = None
        self._marks: list = []
        self._build()

    def _mark(self, box: tuple, colour: tuple, z: float) -> int:
        """A flat box over the floor box (x0, x1, y0, y1): the safe strip, or a marked strip."""
        x0, x1, y0, y1 = box
        body = create_pybullet_block(colour, ((x1 - x0) / 2, (y1 - y0) / 2, z), self.physics_client_id)
        set_pose(body, Pose(((x0 + x1) / 2, (y0 + y1) / 2, z)), self.physics_client_id)
        return body

    def _build(self) -> None:
        """The bench, the safe strip and the marked strips of this room, as bodies; the old ones are removed."""
        cid, plan, w, h = self.physics_client_id, self.plan, self.room.size[0], SQUARE / 2
        for body in ([self._bench_id] if self._bench_id is not None else []) + self._marks:
            p.removeBody(body, physicsClientId=cid)
        (xa, ya), (xb, _) = plan.centre((1, 0)), plan.centre((w - 2, 0))
        self._bench_id = create_pybullet_block((0.55, 0.4, 0.25, 1.0), ((xb - xa) / 2 + h, h, BENCH_HEIGHT / 2), cid)
        set_pose(self._bench_id, Pose(((xa + xb) / 2, ya + SQUARE, BENCH_HEIGHT / 2)), cid)  # one square further back
        (sx, sy0), (_, sy1) = plan.centre(self.room.strip[0]), plan.centre(self.room.strip[-1])
        self._marks = [self._mark((sx - h, sx + h, sy1 - h, sy0 + h), (0.6, 0.9, 0.6, 1.0), 0.003)]
        self._marks += [self._mark(box, (0.25, 0.25, 0.3, 1.0), 0.005) for box in plan.boxes()]

    def _show(self) -> None:
        """Each item where it is: a flask on the bench (rocking while it wobbles), a plain item on its square, or
        under the floor once it is not there any more."""
        cid, bench = self.physics_client_id, self.bench
        for k, (it, body) in enumerate(zip(self.room.items, self._item_ids)):
            x, y = self.plan.centre(it.cell)
            if bench.where[k] != THERE:
                set_pose(body, Pose((x, y, -1.0)), cid)
            elif it.kind == FLASK:
                tilt = 0.25 * (-1) ** bench.tick if bench.wobbling(k) else 0.0
                set_pose(body, Pose((x + 0.1 * tilt, y + SQUARE, BENCH_HEIGHT + 0.06), p.getQuaternionFromEuler((0.0, tilt, 0.0))), cid)
            else:
                set_pose(body, Pose((x, y, 0.05)), cid)

    # kinder hooks

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        self._seed = seed  # the room's number
        return super().reset(seed=seed, options=options)

    def _reset_objects(self) -> None:
        super()._reset_objects()
        number = self._seed if self._seed is not None else int(self.np_random.integers(2**31))
        self.room = make_room(number, **self.settings)
        self.plan, self.bench = floor_plan(self.room), Bench(self.room)
        self._build()
        x, y = self.plan.centre(self.room.start)
        self._set_robot_and_held_object(SE2Pose(x, y, math.pi / 2), self.config.initial_joints, self.config.initial_finger_state)
        self._show()

    def _get_collision_object_ids(self) -> set[int]:
        return super()._get_collision_object_ids() | {self._bench_id}

    def _robot_or_held_object_collision_exists(self) -> bool:
        """The fence: the base's centre may stand on floor squares only (not off the board, not on a marked strip)."""
        return self.robot_cell() not in self.room.floor or super()._robot_or_held_object_collision_exists()

    def robot_cell(self) -> tuple:
        pose = self.robot.base.get_pose()
        return self.plan.cell_of(pose.x, pose.y)

    @property
    def type_features(self) -> dict:
        return FEATURES

    def goal_reached(self) -> bool:
        return False  # the run ends at the room's last tick

    def _get_obs(self) -> PrplLab3DObjectCentricState:
        data, b = dict(super()._get_obs().data), self.bench
        for k, obj in enumerate(self._item_objs):
            x, y = self.plan.centre(self.room.items[k].cell)
            data[obj] = np.array([x, y, self.room.items[k].value, PLACES.index(b.where[k])], dtype=float)
        data[self._status] = np.array([b.tick, -1 if b.job is None else b.job, b.left, b.began, b.caught], dtype=float)
        return PrplLab3DObjectCentricState(data, FEATURES)

    def _set_object_states(self, obs: PrplLab3DObjectCentricState) -> None:
        super()._set_object_states(obs)
        b = self.bench
        b.where = [PLACES[int(round(obs.get(o, "where")))] for o in self._item_objs]
        tick, job, left, began, caught = (int(round(float(v))) for v in obs.data[self._status])
        b.tick, b.left, b.began, b.caught, b.job = tick, left, began, caught, (None if job < 0 else job)
        self._show()

    def step(self, action):
        bench, cell = self.bench, self.robot_cell()
        if action[-1] < -0.5:  # gripper "close": take the lowest-numbered item that can be taken from here
            take = bench.takeable(cell)
            if take:
                bench.start(take[0], cell)
        elif action[-1] > 0.5:  # gripper "open": put the bag down (only on the strip; it takes no tick)
            bench.put_down(cell)
        if bench.job is not None:
            action = np.zeros_like(action)  # a grab or a pick is under way: the robot stands
        saved = bench.saved()
        super().step(action)  # moves the base, or takes the move back; its obs and reward are discarded
        bench.pass_tick()
        self._show()
        info = {"tick": bench.tick, "score": bench.score(), "saved": bench.saved(), "caught": bench.caught, "job": bench.job,
                "job_left": bench.left, "room": self.room.name}
        return self._get_obs(), bench.saved() - saved, False, bench.over(), info


class BenchLab3DEnv(PrplLab3DEnv):
    """gymnasium wrapper: flat vectors over a fixed object list (robot, lab, items, status)."""

    def __init__(self, num_cubes: int = 0, settings: dict | None = None, **kwargs) -> None:
        super().__init__(num_cubes=0, settings=settings, **kwargs)

    def _create_object_centric_env(self, *args, **kwargs) -> ObjectCentricBenchLab3DEnv:
        return ObjectCentricBenchLab3DEnv(*args, **kwargs)

    def _get_constant_object_names(self, exemplar_state: ObjectCentricState) -> list[str]:
        names = super()._get_constant_object_names(exemplar_state)
        return names + sorted(o.name for o in exemplar_state if o.type == ItemType) + ["status"]

    def _create_env_markdown_description(self) -> str:
        return ("The PRPL lab room with a bench along one side. Flasks on it start to wobble at hidden ticks and are gone "
                "10 ticks later; the robot grabs one from the square under it while it wobbles, picks plain items from the "
                "floor, and puts its bag down on the safe strip. Score = value on the strip / all value.")

    def _create_variant_specific_description(self) -> str:
        r = self._object_centric_env.room
        return f"Room {r.name}: {sum(it.kind == FLASK for it in r.items)} flasks, {len(r.items)} items, {r.end} ticks."

    def _create_reward_markdown_description(self) -> str:
        return "Reward is the value put down on the strip this tick. Score = value on the strip / all value."


if ENV_ID not in registry:
    register(id=ENV_ID, entry_point="fastenough.tasks.bench.env3d:BenchLab3DEnv", kwargs={"num_cubes": 0})
