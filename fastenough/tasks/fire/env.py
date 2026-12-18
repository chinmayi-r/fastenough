"""Level 1 of the fire task: kinder's PrplLab3D room with a FireGrid under the floor.

Two classes mirror kinder's own pattern (prpl3d.py): ObjectCentricFireLab3DEnv is the inner env
with object-centric states, FireLab3DEnv is the gymnasium wrapper that fixes the object list and
hands out flat vectors. One env step is one tick (D2); the parent moves the robot, then the fire
spreads, then health is charged if the base stands in a burning cell (D6, A59). Level 1 has no goal:
the episode ends when health reaches 0 (terminated) or after max_ticks (truncated), and the score
is the health fraction left.

Level 2 so far is the room only (chunk 3e, A71): one partition with one 0.8 m doorway, the base stopped
by partition, furniture and the edge of the floor, a safe strip, and the rule check's ignition, so
that room `seed` here is room `seed` in fastenough/tasks/fire/gate.py. Chunk 3f adds the items (fastenough/tasks/fire/items.py):
a gripper "close" starts a pick, "open" starts a drop, the episode also ends when half the floor burns,
and the score is the value banked in the safe strip over the value on the floor at reset.

More tasks sit on level 2 (fastenough/research/fire/TASKS.md), each with its rules in its own file:
"alarm" (alarm.py, a hidden deadline at which the doorway shuts), "glass" (glass.py, pieces that hurt to step on),
"wind" (wind.py, faster spread downwind and a hidden turn), "flood" (flood.py, spreading water: slow wading, wet
items lose value, wet floor does not burn), "people" (people.py, a person to bring out, slowly) and "extinguisher"
(extinguisher.py, sprays that put fire out). All keep the items and the score of the fire task, room for room; the
fire itself is the same except where the task changes it (wind, flood, extinguisher).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Type as TypingType

import numpy as np
import pybullet as p
from pybullet_helpers.geometry import Pose, set_pose
from pybullet_helpers.utils import create_pybullet_block
from relational_structs import Object, ObjectCentricState

from kinder.envs.kinematic3d.prpl3d import (
    ObjectCentricPrplLab3DEnv,
    PrplLab3DEnv,
    PrplLab3DEnvConfig,
    PrplLab3DObjectCentricState,
)
from fastenough.tasks.fire.alarm import Alarm, AlarmRules
from fastenough.tasks.fire.extinguisher import Extinguisher, ExtinguisherRules
from fastenough.tasks.fire.fire import BLOCKED, BURNING, FireGrid, FireGridConfig
from fastenough.tasks.fire.flood import Flood, FloodRules
from fastenough.tasks.fire.glass import Glass, GlassRules
from fastenough.tasks.fire.items import FLOOR, SAVED, ItemRules, Items
from fastenough.tasks.fire.lock import Facts, Lock, LockRules
from fastenough.tasks.fire.people import PeopleRules, place_people
from fastenough.tasks.fire.types import (
    FIRELAB_TYPE_FEATURES,
    JOBS,
    AlarmType,
    ExtinguisherType,
    FireCellType,
    GlassType,
    ItemType,
    LockType,
    PersonType,
    StatusType,
    WaterType,
    WindType,
    cell_name,
    glass_name,
    item_name,
    person_name,
    water_name,
)
from fastenough.tasks.fire.wind import DIRECTIONS, Wind, WindRules

TASKS = ("fire", "alarm", "glass", "wind", "flood", "people", "extinguisher", "combo", "burst", "lockdown",
         "lock", "lock_n25", "lock_n50", "lock_n100")
# The lock tasks (TASKS.md section 16): the doorway is shut until a code is entered; the code comes from a rule in
# words drawn per room, and the suffix is the share of test rooms whose rule is of a kind never seen in training.
LOCKS = {"lock": 0.0, "lock_n25": 0.25, "lock_n50": 0.5, "lock_n100": 1.0}
# The two composed tasks (Dec 1, TASKS.md section 11): "combo" has three hazards at once whose fast rules pull against
# each other (the alarm says hurry, the people are slow to carry, the glass makes the short way cost health); "burst"
# is the fire task until a pipe bursts at a hidden tick between 100 and 300, a hazard the robot is not told about and
# a program written from fire games never saw.
COMPOSED = {"combo": ("alarm", "glass", "people"), "burst": ("flood",), "lockdown": ("alarm",)}
BURST = FloodRules(onset=(100, 300))
# "lockdown" (TASKS.md section 13, made for the router): the fire task, but in half the rooms an alarm the robot was
# never told about sounds at a hidden tick, and 60 ticks later the doorway shuts. Rare, sudden, costly to miss, and
# plain to see once it sounds: the case where knowing when to stop and think should pay.
LOCKDOWN = AlarmRules(warning=60, hidden=True, chance=0.5)


@dataclass(frozen=True)
class FireLabConfig:
    """Task constants (A57, A59). Not a kinder config subclass: those are final (core.FinalConfigMeta)."""

    level: int = 1
    tick_seconds: float = 0.1  # one env step; the real TidyBot's control period (A57)
    max_ticks: int = 500  # 50 s, HAZARD's 1500 frames at 30 fps
    max_base_step: float = 0.05  # metres per tick (0.5 m/s); kinder clips joint deltas by the same number
    health: float = 100.0
    health_loss_per_tick: float = 0.15  # 1.5 HP per second in fire
    block_max_z: float = 0.3  # a lab link whose box bottom is below this stands on the floor and blocks cells
    grid: FireGridConfig = FireGridConfig()
    partitions: tuple = ()  # boxes (x0, x1, y0, y1) in metres; each is a body the base hits and cells that never burn
    partition_height: float = 0.3  # under the folded arm (0.39 m and up), so only the base can touch it (A71)
    safe_y: float = 0.7  # the safe strip is y >= safe_y: grid rows 11 to 14, the rule check's SAFE_ROW (A71)
    items: ItemRules | None = None  # None: no items (level 1)
    end_coverage: float | None = None  # the episode ends when this share of the free floor burns
    items_block_base: bool = False  # False: the base passes over items on the floor, as in the rule check (A71 g)
    alarm: AlarmRules | None = None  # the alarm task: a hidden deadline (firelab/alarm.py)
    glass: GlassRules | None = None  # the glass task: pieces on the floor (firelab/glass.py)
    door: tuple = (-0.3, 0.5, -0.5, -0.3)  # the doorway of ONE_DOORWAY, as a box; the alarm's door shuts it
    wind: WindRules | None = None  # the wind task (wind.py)
    flood: FloodRules | None = None  # the flood task (flood.py)
    people: PeopleRules | None = None  # the people task (people.py)
    extinguisher: ExtinguisherRules | None = None  # the extinguisher task (extinguisher.py)
    lock: LockRules | None = None  # the lock tasks (lock.py)


# One partition across the room at y = -0.4 with a doorway from x = -0.3 to 0.5 (gate.LAYOUTS["one_wide"]).
ONE_DOORWAY = ((-1.5, -0.3, -0.5, -0.3), (0.5, 1.7, -0.5, -0.3))
# Other rooms for experiment 3 (TASKS.md section 13): the doorway moved to the left (columns 2-5), or two doorways
# (columns 2-5 and 10-13, gate.LAYOUTS["two_wide"] without the back split). Each: (partitions, the alarm's door).
LAYOUTS = {
    "one": (ONE_DOORWAY, (-0.3, 0.5, -0.5, -0.3)),
    "left": (((-1.5, -1.1, -0.5, -0.3), (-0.3, 1.7, -0.5, -0.3)), (-1.1, -0.3, -0.5, -0.3)),
    "two": (((-1.5, -1.1, -0.5, -0.3), (-0.3, 0.5, -0.5, -0.3), (1.3, 1.7, -0.5, -0.3)), (-1.1, -0.3, -0.5, -0.3)),
}
DOOR_TASKS = ("alarm", "glass", "combo", "lockdown") + tuple(LOCKS)  # their hazard is the one doorway: not played in the room with two
LEVEL2 = FireLabConfig(
    level=2, partitions=ONE_DOORWAY, health_loss_per_tick=2.0, items=ItemRules(), end_coverage=0.5
)


def level_config(
    level: int = 1, num_items: int | None = None, values: tuple | None = None, task: str = "fire", layout: str = "one"
) -> FireLabConfig:
    """The settings of a level; at level 2 the number of items, their values, the task and the room can be changed."""
    assert task in TASKS, f"task must be one of {TASKS}"
    assert layout in LAYOUTS and not (layout == "two" and task in DOOR_TASKS), f"layout {layout!r} with task {task!r}"
    if level != 2:
        assert task == "fire", "the tasks other than fire are level 2 tasks"
        return FireLabConfig(level=level)
    rules = ItemRules(count=num_items or ItemRules.count, values=tuple(values or ItemRules.values))
    names = COMPOSED.get(task, (task,))
    on = lambda name, make: make() if name in names else None
    return dataclasses.replace(
        LEVEL2, items=rules, partitions=LAYOUTS[layout][0], door=LAYOUTS[layout][1], alarm=on("alarm", (lambda: LOCKDOWN) if task == "lockdown" else AlarmRules), glass=on("glass", GlassRules), wind=on("wind", WindRules),
        flood=on("flood", (lambda: BURST) if task == "burst" else FloodRules), people=on("people", PeopleRules),
        extinguisher=on("extinguisher", ExtinguisherRules),
        lock=LockRules(novel_share=LOCKS[task]) if task in LOCKS else None,
    )


class FireLabObjectCentricState(PrplLab3DObjectCentricState):
    """kinder's lab state plus the fire task's look-ups."""

    @property
    def status(self) -> Object:
        return self.get_object_from_name("status")

    @property
    def health(self) -> float:
        return float(self.get(self.status, "health"))

    @property
    def tick(self) -> int:
        return int(round(self.get(self.status, "tick")))

    @property
    def coverage(self) -> float:
        return float(self.get(self.status, "coverage"))

    def burning_cells(self) -> list[tuple[float, float]]:
        """Centres (x, y) of the cells on fire, read from the state alone."""
        return [
            (float(self.get(o, "x")), float(self.get(o, "y")))
            for o in self.get_objects(FireCellType)
            if int(self.get(o, "state")) == BURNING
        ]


class ObjectCentricFireLab3DEnv(ObjectCentricPrplLab3DEnv):
    """The lab room, a FireGrid, a health counter and a tick counter."""

    def __init__(
        self,
        num_cubes: int = 0,
        firelab_config: FireLabConfig = FireLabConfig(),
        config: PrplLab3DEnvConfig = PrplLab3DEnvConfig(),
        **kwargs,
    ) -> None:
        step = firelab_config.max_base_step
        config = dataclasses.replace(config, max_action_mag=step, check_base_collisions=True)  # base_env.py:810
        super().__init__(num_cubes=num_cubes, config=config, **kwargs)
        self.fl = firelab_config
        on = [t for t, rules in (("alarm", None if firelab_config.alarm and firelab_config.alarm.hidden else firelab_config.alarm), ("glass", firelab_config.glass), ("wind", firelab_config.wind),
                                 ("flood", None if firelab_config.flood and firelab_config.flood.onset else firelab_config.flood),
                                 ("people", firelab_config.people),
                                 ("extinguisher", firelab_config.extinguisher), ("lock", firelab_config.lock)) if rules is not None]
        self.task = "+".join(on) if on else "fire"  # the task's name (two at once are allowed: "alarm+glass"); a flood
        # with an onset (the burst task) is left out of the name, because the robot is not told about it
        self.fire = FireGrid(firelab_config.grid)
        self.blocked_links = self._block_furniture()
        self._partition_ids = self._build_partitions()
        self._seed: int | None = None
        self.room: int | None = None  # level 2: the number of the room this episode is in
        nx, ny = self.fire.config.shape
        # Same order as FireGrid.features(): i outer, j inner.
        self._cells = [Object(cell_name(i, j), FireCellType) for i in range(nx) for j in range(ny)]
        self._status = Object("status", StatusType)
        self._health = firelab_config.health
        self._tick = 0
        rules = firelab_config.items
        self.items = Items(rules) if rules else None
        n = rules.count if rules else 0
        self._item_objs = [Object(item_name(k), ItemType) for k in range(n)]
        blue = (0.1, 0.3, 0.9, 1.0)  # one 10 cm box per item, to see it and (if switched on) to bump into it
        self._item_ids = [create_pybullet_block(blue, (0.05, 0.05, 0.05), self.physics_client_id) for _ in range(n)]
        self.alarm = Alarm(firelab_config.alarm) if firelab_config.alarm else None
        self.door_closed = False
        self.door_cells, self.door_keep_out = self._door_cells()
        self._alarm_obj = Object("alarm", AlarmType)
        self._door_id = None
        self.lock = Lock(firelab_config.lock) if firelab_config.lock else None
        self._lock_obj = Object("lock", LockType)
        if (self.alarm is not None and self.alarm.rules.effect == "door") or self.lock is not None:
            x0, x1, y0, y1 = firelab_config.door
            half = ((x1 - x0) / 2, (y1 - y0) / 2, firelab_config.partition_height / 2)
            self._door_id = create_pybullet_block((0.8, 0.1, 0.1, 1.0), half, self.physics_client_id)
        self.glass = Glass(firelab_config.glass) if firelab_config.glass else None
        g = firelab_config.glass.count if firelab_config.glass else 0
        self._glass_objs = [Object(glass_name(k), GlassType) for k in range(g)]
        clear = (0.6, 0.9, 0.9, 1.0)  # one flat pale box per cell with pieces
        self._glass_ids = [create_pybullet_block(clear, (0.07, 0.07, 0.005), self.physics_client_id) for _ in range(g)]
        fl = firelab_config
        self.wind = Wind(fl.wind) if fl.wind else None
        self._wind_obj = Object("wind", WindType)
        self.flood = Flood(fl.flood, (nx, ny)) if fl.flood else None
        self._water_objs = [Object(water_name(i, j), WaterType) for i in range(nx) for j in range(ny)] if fl.flood else []
        self._person_objs = [Object(person_name(k), PersonType) for k in range(fl.people.count)] if fl.people else []
        orange = (1.0, 0.55, 0.1, 1.0)  # a person: a taller box than an item
        self._person_ids = [create_pybullet_block(orange, (0.06, 0.06, 0.15), self.physics_client_id) for _ in self._person_objs]
        self.extinguisher = Extinguisher(fl.extinguisher) if fl.extinguisher else None
        self._ext_obj = Object("extinguisher", ExtinguisherType)
        self._ext_id = (create_pybullet_block((0.9, 0.0, 0.0, 1.0), (0.04, 0.04, 0.12), self.physics_client_id)
                        if fl.extinguisher else None)

    def _place_lock(self, lit) -> None:
        """The lock tasks: the keypad on the robot's side next to the doorway, the rule and the code; the door shut."""
        home = self.config.robot_base_home_pose
        start = self.fire.cell_of(home.x, home.y)
        door_row = min(j for _, j in self.door_cells)
        it = self.items
        facts = Facts(items=tuple((tuple(it.cells[k]), float(it.start[k])) for k in range(it.rules.count)),
                      robot=tuple(start), fire=tuple(lit), door_row=door_row)
        taken = set(it.cells) | {tuple(lit), tuple(start)}
        below = max(j for _, j in self.door_cells)  # the doorway's cells; the keypad stands two rows past them
        spots = sorted((c for c in self.standable() if c not in taken and c[1] == below + 2 and c not in self.door_cells),
                       key=lambda c: abs(c[0] - min(i for i, _ in self.door_cells)))
        self.lock.place(self.room, facts, spots[0] if spots else start)
        self.door_closed = True

    def _door_cells(self) -> tuple[set, set]:
        """The cells under the door, and those cells with the cells around them (where the base would touch it)."""
        x0, x1, y0, y1 = self.fl.door
        nx, ny = self.fire.config.shape
        under = {(i, j) for i in range(nx) for j in range(ny) if x0 <= self.fire.center_of(i, j)[0] <= x1
                 and y0 <= self.fire.center_of(i, j)[1] <= y1}
        near = {(i + a, j + b) for i, j in under for a in (-1, 0, 1) for b in (-1, 0, 1)}
        return under, near

    # Half the base's width (x) and depth (y), measured by Chinmayi (A124: it touches the shut door at 0.275 m), and a
    # margin. Before Dec 2 the door waited only for the base's centre to leave the cells around the doorway, so it
    # could shut on the back half of a robot walking out, which then could not move again.
    BASE_HALF = (0.26, 0.275)
    DOOR_MARGIN = 0.01

    def _clear_of_door(self, x: float, y: float) -> bool:
        """True when no part of the base overlaps the doorway's box, so the door can shut without holding the robot."""
        x0, x1, y0, y1 = self.fl.door
        hx, hy = self.BASE_HALF
        m = self.DOOR_MARGIN
        return x + hx < x0 - m or x - hx > x1 + m or y + hy < y0 - m or y - hy > y1 + m

    def _show_door_and_glass(self) -> None:
        """The door in its doorway once shut, else under the floor; each piece on its cell until swept."""
        cid = self.physics_client_id
        if self._door_id is not None:
            x0, x1, y0, y1 = self.fl.door
            z = self.fl.partition_height / 2 if self.door_closed else -1.0
            set_pose(self._door_id, Pose(((x0 + x1) / 2, (y0 + y1) / 2, z)), cid)
        for k, body in enumerate(self._glass_ids):
            if k < len(self.glass.placed):
                x, y = self.fire.center_of(*self.glass.placed[k])
                z = 0.005 if self.glass.placed[k] in self.glass.cells else -1.0
            else:
                x, y, z = 0.0, 0.0, -1.0
            set_pose(body, Pose((x, y, z)), cid)

    def standable(self) -> set:
        """Cells the base may centre on: none of the 9 cells around and under it is a wall, furniture or the shut door."""
        key = self.door_closed  # walls and furniture never change; only the door does
        if getattr(self, "_standable", (None, None))[0] != key:
            nx, ny = self.fire.config.shape
            solid = {(int(i), int(j)) for i, j in np.argwhere(self.fire.state == BLOCKED)}
            cells = {
                (i, j) for i in range(nx) for j in range(ny)
                if not any((i + a, j + b) in solid for a in (-1, 0, 1) for b in (-1, 0, 1))
            }
            self._standable = (key, frozenset(cells - self.door_keep_out if self.door_closed else cells))
        return self._standable[1]

    def robot_cell(self) -> tuple[int, int] | None:
        pose = self.robot.base.get_pose()
        return self.fire.cell_of(pose.x, pose.y)

    def _show_items(self) -> None:
        """Put each item's box on its cell, or under the floor once it has been picked."""
        n = self.items.rules.count
        for k, body in enumerate(self._item_ids + self._person_ids):
            x, y = self.fire.center_of(*self.items.cells[k])
            z = (0.15 if k >= n else 0.05) if self.items.where[k] == FLOOR else -1.0
            set_pose(body, Pose((x, y, z)), self.physics_client_id)
        if self._ext_id is not None:
            x, y = self.fire.center_of(*self.extinguisher.cell)
            set_pose(self._ext_id, Pose((x, y, -1.0 if self.extinguisher.held else 0.12)), self.physics_client_id)

    def _block_furniture(self) -> list[str]:
        """Block the cells under every lab link that stands on the floor; return the link names."""
        cid, lab = self.physics_client_id, self._lab_id
        c = self.fire.config
        room_area = (c.x_max - c.x_min) * (c.y_max - c.y_min)
        names = []
        for link in range(-1, p.getNumJoints(lab, physicsClientId=cid)):
            (x0, y0, z0), (x1, y1, _) = p.getAABB(lab, link, physicsClientId=cid)
            if z0 > self.fl.block_max_z or (x1 - x0) * (y1 - y0) > 0.5 * room_area:
                continue  # hangs on the wall, or a room-sized shell (a guard; this URDF has none)
            if self.fire.block_box(x0, x1, y0, y1) > 0:
                name = "base" if link == -1 else p.getJointInfo(lab, link, physicsClientId=cid)[12].decode()
                names.append(name)
        return names

    def _build_partitions(self) -> list[int]:
        """One grey box per partition piece, standing on the floor; block the cells under it."""
        ids, half_z = [], self.fl.partition_height / 2
        for x0, x1, y0, y1 in self.fl.partitions:
            half = ((x1 - x0) / 2, (y1 - y0) / 2, half_z)
            body = create_pybullet_block((0.45, 0.45, 0.5, 1.0), half, self.physics_client_id)
            set_pose(body, Pose(((x0 + x1) / 2, (y0 + y1) / 2, half_z)), self.physics_client_id)
            self.fire.block_box(x0, x1, y0, y1)
            ids.append(body)
        return ids

    def in_safe_strip(self, x: float, y: float) -> bool:  # pylint: disable=unused-argument
        return y >= self.fl.safe_y

    def _safe_mask(self) -> np.ndarray:
        """True for the cells of the safe strip (the flood's `dry` when water must stay out of it)."""
        nx, ny = self.fire.config.shape
        return np.array([[self.in_safe_strip(*self.fire.center_of(i, j)) for j in range(ny)] for i in range(nx)])

    def ignitable(self) -> list[tuple[int, int]]:
        """Cells where the fire may start: free floor, outside the safe strip, not under the robot's home."""
        home = self.config.robot_base_home_pose
        cells = [(int(i), int(j)) for i, j in np.argwhere(self.fire.state != BLOCKED)]
        return [
            c for c in cells
            if c != self.fire.cell_of(home.x, home.y) and not self.in_safe_strip(*self.fire.center_of(*c))
        ]

    # kinder hooks

    def _get_collision_object_ids(self) -> set[int]:
        solid = self._partition_ids + (self._item_ids if self.fl.items_block_base else [])
        solid = solid + ([self._door_id] if self._door_id is not None else [])  # under the floor until it shuts
        return super()._get_collision_object_ids() | set(solid)

    def _robot_or_held_object_collision_exists(self) -> bool:
        """kinder reverts a move when this is true. Added: the fence, base centre off the floor grid (A71)."""
        pose = self.robot.base.get_pose()
        off_floor = self.fire.cell_of(pose.x, pose.y) is None
        return off_floor or super()._robot_or_held_object_collision_exists()

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        self._seed = seed  # level 2 names its room by the seed
        return super().reset(seed=seed, options=options)

    @property
    def state_cls(self) -> TypingType[FireLabObjectCentricState]:
        return FireLabObjectCentricState

    @property
    def type_features(self) -> dict:
        return FIRELAB_TYPE_FEATURES

    def goal_reached(self) -> bool:
        return False  # level 1 has no goal state; the episode ends by health or the tick cap

    def _reset_objects(self) -> None:
        super()._reset_objects()
        if self.fl.level == 1:
            self.fire.rng = self.np_random  # gymnasium's seeded generator, so a seed fixes the ignition
            self.fire.reset()
        else:  # room `seed` of the rule check: the same generator and the same choice (gate.fire_history)
            self.room = self._seed if self._seed is not None else int(self.np_random.integers(2**31))
            self.fire.rng = np.random.default_rng(self.room)
            floor = self.ignitable()
            lit = self.fire.reset(floor[int(self.fire.rng.integers(len(floor)))])
            if self.items is not None:
                self.items.place([c for c in floor if c != lit], self.room)  # gate.make_world's floor
                taken = set(self.items.cells) | {lit}
                if self.fl.people is not None:
                    door_row = min(j for _, j in self.door_cells)
                    far = [c for c in floor if c not in taken and (c[1] < door_row or not self.fl.people.beyond_door)]
                    self.items.add_people(self.fl.people, place_people(self.fl.people, far, self.room))
                    taken |= set(self.items.cells)
                if self.extinguisher is not None:
                    spots = [c for c in floor if c not in taken]
                    if self.fl.extinguisher.near_start:
                        home = self.config.robot_base_home_pose
                        hi, hj = self.fire.cell_of(home.x, home.y)
                        spots = [c for c in spots if max(abs(c[0] - hi), abs(c[1] - hj)) <= 2] or spots
                    self.extinguisher.place(spots, self.room)
                self._show_items()
            if self.wind is not None:
                self.wind.place(self.room)
            if self.flood is not None:
                self.flood.place([c for c in floor if c != lit], self.room)
            self.door_closed = False
            if self.alarm is not None:
                self.alarm.place(self.room)
            if self.lock is not None:
                self._place_lock(lit)
            if self.glass is not None:
                home = self.config.robot_base_home_pose
                taken = set(self.items.cells if self.items else []) | {self.fire.cell_of(home.x, home.y)}
                floor = sorted(
                    c for c in self.standable()
                    if c not in taken and (self.glass.rules.in_safe_strip or not self.in_safe_strip(*self.fire.center_of(*c)))
                )
                doorway = sorted(self.door_cells & self.standable()) if self.glass.rules.doorway else []
                self.glass.place(floor, self.room, first=doorway)
            self._show_door_and_glass()
        self._health = self.fl.health
        self._tick = 0

    def _get_obs(self) -> FireLabObjectCentricState:
        data = dict(super()._get_obs().data)
        for obj, row in zip(self._cells, self.fire.features()):
            data[obj] = np.array(row)
        it, gl, ex = self.items, self.glass, self.extinguisher
        kind, job_item = it.job if it and it.job else (None, -1)
        left = it.left if it else 0
        ny = self.fire.config.shape[1]
        if gl is not None and gl.job is not None:
            kind, job_item, left = "sweep", gl.job[0] * ny + gl.job[1], gl.left
        if ex is not None and ex.job is not None:
            kind, left = ex.job, ex.left
            job_item = ex.target[0] * ny + ex.target[1] if ex.target else -1
        lk = self.lock
        if lk is not None and lk.job is not None:
            kind, job_item, left = lk.job, -1, lk.left
        data[self._status] = np.array(
            [self._tick, self._health, self.fire.coverage(), self.fl.level, JOBS.index(kind), job_item, left],
            dtype=float,
        )
        for k, obj in enumerate(self._item_objs):
            x, y = self.fire.center_of(*it.cells[k])
            data[obj] = np.array([x, y, it.value[k], it.start[k], it.where[k]], dtype=float)
        if self.alarm is not None:
            data[self._alarm_obj] = np.array([self.alarm.deadline, float(self.door_closed)], dtype=float)
        for k, obj in enumerate(self._glass_objs):
            cell = gl.placed[k] if k < len(gl.placed) else None
            x, y = self.fire.center_of(*cell) if cell else (0.0, 0.0)
            data[obj] = np.array([x, y, -1.0 if cell is None else float(cell in gl.cells)], dtype=float)  # -1: unused
        if self.wind is not None:
            w = self.wind
            data[self._wind_obj] = np.array([DIRECTIONS.index(w.first), DIRECTIONS.index(w.then), w.turn_at], dtype=float)
        if self.flood is not None:
            for obj, (x, y, _), wet in zip(self._water_objs, self.fire.features(), self.flood.wet.ravel()):
                data[obj] = np.array([x, y, float(wet)], dtype=float)
        n = it.rules.count if it else 0
        for k, obj in enumerate(self._person_objs):
            x, y = self.fire.center_of(*it.cells[n + k])
            data[obj] = np.array([x, y, it.value[n + k], it.start[n + k], it.where[n + k]], dtype=float)
        if ex is not None:
            x, y = self.fire.center_of(*ex.cell)
            data[self._ext_obj] = np.array([x, y, float(ex.held), ex.charges, ex.put_out], dtype=float)
        if lk is not None:
            x, y = self.fire.center_of(*lk.keypad)
            data[self._lock_obj] = np.array([lk.kind, lk.code, lk.shown, x, y, float(lk.locked), lk.attempts, lk.digit], dtype=float)
        return FireLabObjectCentricState(data, FIRELAB_TYPE_FEATURES)

    def _set_object_states(self, obs: PrplLab3DObjectCentricState) -> None:
        super()._set_object_states(obs)
        assert isinstance(obs, FireLabObjectCentricState)
        states = np.array([obs.get(o, "state") for o in self._cells])
        self.fire.state[:] = states.reshape(self.fire.config.shape).astype(np.int8)
        self._health, self._tick = obs.health, obs.tick
        self.fire.tick = self._tick
        kind = JOBS[int(round(obs.get(self._status, "job")))]
        if self.alarm is not None:
            deadline, closed = (float(v) for v in obs.data[self._alarm_obj])
            self.alarm.deadline, self.door_closed = int(round(deadline)), closed > 0.5
        gl = self.glass
        if gl is not None:
            rows = [obs.data[o] for o in self._glass_objs]
            gl.placed = [self.fire.cell_of(float(r[0]), float(r[1])) for r in rows if r[2] > -0.5]
            gl.cells = {self.fire.cell_of(float(r[0]), float(r[1])) for r in rows if r[2] > 0.5}
            ny = self.fire.config.shape[1]
            q = int(round(obs.get(self._status, "job_item")))
            gl.job = divmod(q, ny) if kind == "sweep" else None
            gl.left = int(round(obs.get(self._status, "job_left"))) if kind == "sweep" else 0
        self._show_door_and_glass()
        if self.wind is not None:
            first, then, turn_at = (float(v) for v in obs.data[self._wind_obj])
            self.wind.first, self.wind.then, self.wind.turn_at = DIRECTIONS[int(first)], DIRECTIONS[int(then)], int(round(turn_at))
        if self.flood is not None:
            wet = np.array([obs.get(o, "wet") for o in self._water_objs]) > 0.5
            self.flood.wet[:] = wet.reshape(self.fire.config.shape)
        ex = self.extinguisher
        if ex is not None:
            x, y, held, charges, put_out = (float(v) for v in obs.data[self._ext_obj])
            ex.cell, ex.held, ex.charges, ex.put_out = self.fire.cell_of(x, y), held > 0.5, int(round(charges)), int(round(put_out))
            ex.job = kind if kind in ("take", "spray") else None
            ex.left = int(round(obs.get(self._status, "job_left"))) if ex.job else 0
            q = int(round(obs.get(self._status, "job_item")))
            ex.target = divmod(q, self.fire.config.shape[1]) if kind == "spray" else None
        lk = self.lock
        if lk is not None:
            kind_, code, shown, x, y, locked, attempts, digit = (float(v) for v in obs.data[self._lock_obj])
            lk.kind, lk.code, lk.shown, lk.keypad = int(round(kind_)), int(round(code)), int(round(shown)), self.fire.cell_of(x, y)
            lk.locked, lk.attempts, lk.digit = locked > 0.5, int(round(attempts)), int(round(digit))
            lk.job = kind if kind in ("code", "lockout") else None
            lk.left = int(round(obs.get(self._status, "job_left"))) if lk.job else 0
            if self.alarm is None:
                self.door_closed = lk.locked
            self._show_door_and_glass()
        it = self.items
        if it is None:
            return
        n = it.rules.count
        if len(it.cells) < n + len(self._person_objs):  # set_state before the items held their people
            it.add_people(self.fl.people, [(0, 0)] * (n + len(self._person_objs) - len(it.cells)))
        for k, obj in enumerate(self._item_objs + self._person_objs):
            x, y, value, start, where = (float(v) for v in obs.data[obj])
            it.cells[k], it.value[k], it.start[k], it.where[k] = self.fire.cell_of(x, y), value, start, int(round(where))
        it.job = (kind, int(round(obs.get(self._status, "job_item")))) if kind in ("pick", "drop") else None
        it.left = int(round(obs.get(self._status, "job_left"))) if it.job else 0
        self._show_items()

    def slow_now(self) -> float:
        """How many times slower the base moves this tick: wading (flood) and walking with a person (people)."""
        pose, it, slow = self.robot.base.get_pose(), self.items, 1.0
        if self.flood is not None and self.flood.is_wet(self.fire.cell_of(pose.x, pose.y)):
            slow *= self.fl.flood.slow  # wading
        if it is not None and it.people is not None and it.with_person():
            slow *= it.people.slow  # with a person
        return slow

    def step(self, action):
        it, gl, ex, pose = self.items, self.glass, self.extinguisher, self.robot.base.get_pose()
        before = self.fire.cell_of(pose.x, pose.y)
        sweeping = ((gl is not None and gl.job is not None) or (ex is not None and ex.job is not None)
                    or (self.lock is not None and self.lock.job is not None))
        slow = self.slow_now()
        if slow > 1.0:
            action = np.array(action, dtype=float)
            action[:3] = action[:3] / slow
        if it is not None:
            if action[-1] < -0.5 and not sweeping:  # gripper "close": start a pick (refused if busy or nothing in reach)
                it.start_pick(self.fire.cell_of(pose.x, pose.y))
            elif action[-1] > 0.5 and not sweeping:  # gripper "open": start a drop (refused outside the safe strip)
                it.start_drop(self.in_safe_strip(pose.x, pose.y))
            if it.job:
                action = np.zeros_like(action)  # a pick or drop is under way: the robot stands still
        if sweeping:
            action = np.zeros_like(action)  # so is a sweep, or taking or spraying the extinguisher
        burning = set(self.fire.burning_cells())  # on fire when this tick began: these drain the items
        super().step(action)  # moves the robot (or reverts on collision); its obs and reward are discarded
        if ex is not None and ex.job is not None:
            ex.tick(self.fire.state, self.fire.ignition)  # a spray that ends now puts the fire out before it spreads again
            self._show_items()
        if self.lock is not None and self.lock.job is not None and self.lock.tick():
            self.door_closed = False  # the right digit: the doorway opens for good
            self._show_door_and_glass()
        factors = self.wind.factors(self._tick) if self.wind is not None else None
        ignited = self.fire.step(factors, self.flood.wet if self.flood is not None else None)
        if self.wind is not None:
            ignited += len(self.wind.throw_embers(self.fire.state, self._tick, self.flood.wet if self.flood is not None else None))
        if self.flood is not None:
            if self.flood.started(self._tick):
                safe = self._safe_mask() if not self.fl.flood.in_safe_strip else None
                self.flood.step(self.fire.state, safe)
            self.flood.burst(self._tick + 1)  # the pipe bursts: the leak is wet from the next tick on
        pose = self.robot.base.get_pose()
        in_fire = self.fire.is_burning(pose.x, pose.y)
        loss = self.fl.health_loss_per_tick if in_fire else 0.0
        if gl is not None:
            loss += gl.entered(before, self.fire.cell_of(pose.x, pose.y))  # stepped onto pieces this tick
            gl.tick()
            self._show_door_and_glass()
        self._health = max(0.0, self._health - loss)
        self._tick += 1
        al = self.alarm
        if al is not None and al.rules.effect == "door" and not self.door_closed and al.passed(self._tick):
            if self._clear_of_door(pose.x, pose.y):  # it waits for the whole base to clear the doorway
                self.door_closed = True
                self._show_door_and_glass()
        info = {
            "tick": self._tick,
            "health": self._health,
            "in_fire": in_fire,
            "in_safe": self.in_safe_strip(pose.x, pose.y),
            "ignited": ignited,
            "coverage": self.fire.coverage(),
            "score": self._health / self.fl.health,
        }
        if al is not None:
            info.update(alarm_on=al.on(self._tick), door_open=not self.door_closed)
        if gl is not None:
            info.update(glass_steps=gl.steps_on, glass_left=len(gl.cells))
        if self.wind is not None:
            info.update(wind=self.wind.direction(self._tick), wind_turned=self.wind.turned(self._tick))
        if self.flood is not None:
            info.update(wet=int(self.flood.wet.sum()), wading=self.flood.is_wet(self.fire.cell_of(pose.x, pose.y)))
        if ex is not None:
            info.update(extinguisher_held=ex.held, charges=ex.charges, put_out=ex.put_out)
        if self.lock is not None:
            info.update(locked=self.lock.locked, attempts_left=self.lock.attempts, lock_novel=self.lock.novel)
        end = self.fl.end_coverage
        terminated = self._health <= 0.0 or (end is not None and info["coverage"] >= end - 1e-9)
        terminated = terminated or (al is not None and al.rules.effect == "end" and al.passed(self._tick))
        truncated = self._tick >= self.fl.max_ticks
        if it is None:
            return self._get_obs(), -loss, terminated, truncated, info
        banked = it.total(SAVED)
        it.burn(burning)
        if self.flood is not None:
            it.soak(self.flood.wet, self.fl.flood.drain)
        it.tick(running=not (terminated or truncated))
        self._show_items()
        info.update(score=it.score(), saved=it.total(SAVED), job=it.job, job_left=it.left)
        return self._get_obs(), it.total(SAVED) - banked, terminated, truncated, info


class FireLab3DEnv(PrplLab3DEnv):
    """gymnasium wrapper: flat vectors over a fixed object list (robot, lab, cubes, cells, status)."""

    def __init__(
        self,
        num_cubes: int = 0,
        level: int = 1,
        firelab_config: FireLabConfig | None = None,
        num_items: int | None = None,
        values: tuple | None = None,
        task: str = "fire",
        layout: str = "one",
        **kwargs,
    ) -> None:
        cfg = firelab_config if firelab_config is not None else level_config(level, num_items, values, task, layout)
        super().__init__(num_cubes=num_cubes, firelab_config=cfg, **kwargs)

    def _create_object_centric_env(self, *args, **kwargs) -> ObjectCentricFireLab3DEnv:
        return ObjectCentricFireLab3DEnv(*args, **kwargs)

    def _get_constant_object_names(self, exemplar_state: ObjectCentricState) -> list[str]:
        names = super()._get_constant_object_names(exemplar_state)
        names += sorted(o.name for o in exemplar_state if o.type in (FireCellType, ItemType))  # cells, then items
        names += sorted(o.name for o in exemplar_state if o.type in (AlarmType, GlassType))  # alarm, then glass
        later = (WindType, WaterType, PersonType, ExtinguisherType, LockType)  # the later tasks, each in its own block
        for kind in later:
            names += sorted(o.name for o in exemplar_state if o.type == kind)
        return names + ["status"]

    def _create_env_markdown_description(self) -> str:
        return (
            "The PRPL lab room with a fire that starts in one random floor cell and spreads to "
            "neighbouring cells each tick. Level 1: stay out of the fire. Level 2: carry items to the "
            "safe strip before they burn; only items dropped there count."
        )

    def _create_variant_specific_description(self) -> str:
        fl = self._object_centric_env.fl
        if fl.level == 2:
            text = "Level 2: one partition with a doorway; ends at health 0, half the floor burning, or max_ticks."
            if fl.alarm and not fl.alarm.hidden:  # the lockdown task tells nothing about an alarm
                text += (f" Alarm: a hidden deadline between ticks {fl.alarm.earliest} and {fl.alarm.latest}; the alarm "
                         f"sounds {fl.alarm.warning} ticks before it; then " + ("the doorway shuts." if fl.alarm.effect == "door"
                                                                                else "the episode ends."))
            if fl.glass:
                text += (f" Glass: {fl.glass.count} cells have pieces; stepping onto one costs {fl.glass.damage:g} health; "
                         f"a sweep clears one in {fl.glass.sweep_ticks} ticks.")
            if fl.wind:
                text += (f" Wind: the fire spreads {fl.wind.strength:g} times faster downwind and slower upwind; the wind "
                         f"turns at a hidden tick between {fl.wind.earliest} and {fl.wind.latest}.")
            if fl.flood and not fl.flood.onset:  # the burst task tells nothing about water
                text += (f" Flood: water spreads from a leak; wading is {fl.flood.slow:g} times slower, an item in water loses "
                         f"{100 * fl.flood.drain:g} % of its value per tick, and wet floor does not burn.")
            if fl.people:
                text += (f" People: {fl.people.count} to bring out, worth {fl.people.value:g} each; helping one up takes "
                         f"{fl.people.pick_ticks} ticks and walking with them is {fl.people.slow:g} times slower.")
            if fl.lock:
                text += (f" Lock: the doorway is shut until a one-digit code is entered at a keypad; the code follows a rule "
                         f"given in words; a wrong digit costs {fl.lock.penalty_ticks} ticks; {fl.lock.attempts} attempts.")
            if fl.extinguisher:
                text += (f" Extinguisher: {fl.extinguisher.charges} sprays, each puts out the fire around a cell up to "
                         f"{fl.extinguisher.reach} cells away in {fl.extinguisher.spray_ticks} ticks.")
            return text
        return "Level 1: no objects, no goal; the episode ends at health 0 or after max_ticks."

    def _create_reward_markdown_description(self) -> str:
        if self._object_centric_env.fl.level == 2:
            return "Reward is the value banked this tick. Score = value banked / value on the floor at reset."
        return "Reward is minus the health lost this tick (0 outside fire). Score = health left / 100."
