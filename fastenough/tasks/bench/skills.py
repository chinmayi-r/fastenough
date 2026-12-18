"""Skills and a session for the falling object's 3D room: what an agent sees, the menu, and carrying a command out.

The command set is the grid version's (fastenough/design/bench_grid.py, "Commands"), exactly, and so is the dictionary
an agent sees (bench_grid.observe: the same keys and values), so every player of design/bench_players.py and
bench_search.py plays the 3D room unchanged. Each skill steps the env once a tick until it is done, as the fire room's
skills do (fastenough/tasks/fire/skills.py): a square is 4 ticks, a pick 10, a grab 5, a put-down none.

Session.do carries one command out as bench_grid.step and advance do, from the same room file: the walk is the room's
own shortest way (rooms.nearest, rooms.path: the same ties); "fetch" then picks a plain item, or stands under a flask
until it wobbles and grabs (auto_grab on; take_early: grabs on arrival; auto_grab off: only walks there); "grab" grabs
at once; "home" walks to the nearest strip cell and puts the bag down in no time; "wait" stands. A grab the room refuses
(too late) leaves the command ending on arrival with nothing. A command that changes nothing (the tick, the robot's
cell, where every item is) costs one tick. The run's end cuts a walk, a grab or a pick where it is. The room's cut_walk
is refused: a command is never cut. Commands are judged legal by the grid version's rule (legal), and play() runs a
player to the end as bench_grid.play does.
"""

from __future__ import annotations

import time
from typing import NamedTuple

import numpy as np

from fastenough.tasks.bench.rooms import BAG, FLASK, GONE, PLAIN, RUINED, SETTINGS, THERE, nearest, path


class Result(NamedTuple):
    ticks: int  # env steps the command used
    done: bool  # the walk arrived and what was to happen there happened
    reason: str  # "ok", "refused", "blocked" or "episode over"


class Game(NamedTuple):
    score: float
    caught: int  # flasks grabbed while they wobbled
    tipped: int  # flasks that wobbled on the bench: caught, or gone by the end
    commands: list  # (the tick it began, the command, the tick it ended)
    ticks: int  # the tick the last command ended


class Skills:
    """Wraps one BenchLab3DEnv. Call env.reset first, then start(); skills step the env themselves."""

    def __init__(self, env) -> None:
        self.env = env
        self.inner = env.unwrapped._object_centric_env  # pylint: disable=protected-access
        self.start()

    def start(self) -> None:
        """Call after every env.reset."""
        self.over, self.ticks, self.info, self.sim_seconds = False, 0, {}, 0.0

    @property
    def room(self):
        return self.inner.room

    @property
    def bench(self):
        return self.inner.bench

    def cell(self) -> tuple:
        return self.inner.robot_cell()

    def _step(self, dx: float = 0.0, dy: float = 0.0) -> None:
        action = np.zeros(11, dtype=np.float32)
        action[0], action[1] = dx, dy
        began = time.perf_counter()
        *_, terminated, truncated, self.info = self.env.step(action)
        self.sim_seconds += time.perf_counter() - began
        self.ticks += 1
        self.over = terminated or truncated

    def _drive(self, cell: tuple) -> bool:
        """Drive the base to the centre of a neighbouring square, STEP a tick. False if a move is refused."""
        tx, ty = self.inner.plan.centre(cell)
        step = self.inner.config.max_action_mag
        while True:
            pose = self.inner.robot.base.get_pose()
            dx, dy = tx - pose.x, ty - pose.y
            if max(abs(dx), abs(dy)) < 1e-4:
                return True  # arrived: also on the run's last tick, when the grid version counts the walk as whole
            if self.over:
                return False
            self._step(float(np.clip(dx, -step, step)), float(np.clip(dy, -step, step)))
            now = self.inner.robot.base.get_pose()
            if abs(now.x - pose.x) + abs(now.y - pose.y) < 1e-9:
                return False

    def walk(self, goals) -> Result:
        """Walk the room's own shortest way to the nearest of `goals` (the one listed first on a tie)."""
        since, floor = self.ticks, self.room.floor
        _, goal = nearest(floor, self.cell(), goals)
        for cell in path(floor, self.cell(), goal):
            if not self._drive(cell):
                return Result(self.ticks - since, False, "episode over" if self.over else "blocked")
        return Result(self.ticks - since, True, "ok")

    def wait(self, ticks: int) -> Result:
        since = self.ticks
        while not self.over and self.ticks - since < ticks:
            self._step()
        return Result(self.ticks - since, self.ticks - since == ticks, "ok" if self.ticks - since == ticks else "episode over")

    def stand_under(self, k: int) -> None:
        """Stand while flask k is on the bench and quiet."""
        while not self.over and self.bench.where[k] == THERE and self.bench.since(k) is None:
            self._step()

    def take(self, k: int) -> Result:
        """Grab or pick item k from here; the robot stands while it lasts. done = it is in the bag (ruined or not)."""
        since = self.ticks
        if not self.bench.start(k, self.cell()):
            return Result(0, False, "refused")
        while not self.over and self.bench.job is not None:
            self._step()
        return Result(self.ticks - since, self.bench.where[k] in (BAG, RUINED), "ok" if self.bench.job is None else "episode over")

    def put_down(self) -> Result:
        return Result(0, self.bench.put_down(self.cell()), "ok")

    def score(self) -> float:
        return self.bench.score()


def legal(obs: dict, command) -> bool:
    """bench_grid.legal, word for word: whether a command may be given now."""
    if not isinstance(command, tuple) or not command:
        return False
    if command[0] == "home":
        return len(command) == 1
    if len(command) != 2:
        return False
    name, arg = command
    if name == "wait":
        return isinstance(arg, int) and arg >= 1
    if name == "go":
        return isinstance(arg, tuple) and arg in obs["floor"]
    if name in ("fetch", "grab") and isinstance(arg, int) and 0 <= arg < len(obs["items"]):
        item, free = obs["items"][arg], len(obs["in_bag"]) < obs["bag"]
        return free and item["where"] == THERE and (name == "fetch" or item["kind"] == FLASK)
    return False


class Session:
    """One run, seen from outside: observe(), menu(), do(command). Make a new one after every env.reset."""

    def __init__(self, skills: Skills, unfair: bool = False) -> None:
        if skills.room.cut_walk:
            raise ValueError("cut_walk: the 3D room never cuts a command")
        self.skills, self.unfair, self.history = skills, unfair, []

    def observe(self) -> dict:
        """bench_grid.observe's dictionary: all a player may see. unfair adds the hidden moments (foresight only)."""
        s, room, bench = self.skills, self.skills.room, self.skills.bench
        items = tuple({"id": k, "kind": it.kind, "cell": it.cell, "stand": room.stands[k], "value": it.value,
                       "range": (it.lo, it.hi) if it.kind == FLASK else None, "where": bench.where[k],
                       "since": bench.since(k) if it.kind == FLASK and bench.where[k] == THERE else None}
                      for k, it in enumerate(room.items))
        obs = {"tick": bench.tick, "robot": s.cell(), "items": items, "floor": room.floor, "strip": room.strip,
               "size": room.size, "in_bag": tuple(bench.carried()), "saved": bench.saved(), "total": room.total}
        obs.update({name: getattr(room, name) for name in SETTINGS})
        if self.unfair:
            obs["hidden"] = room.hidden
        return obs

    def menu(self, obs: dict | None = None) -> list:
        """The commands worth offering now: fetch (and grab, a flask) each item still there while the bag has room, go
        to where each is taken and to the strip, home with something in the bag, wait one tick."""
        obs = obs or self.observe()
        here, free = obs["robot"], len(obs["in_bag"]) < obs["bag"]
        there = [i for i in obs["items"] if i["where"] == THERE]
        out = [("fetch", i["id"]) for i in there if free] + [("grab", i["id"]) for i in there if free and i["kind"] == FLASK]
        goals = [nearest(obs["floor"], here, i["stand"])[1] for i in obs["items"]] + [nearest(obs["floor"], here, obs["strip"])[1]]
        out += [("go", c) for c in dict.fromkeys(goals) if c != here] + ([("home",)] if obs["in_bag"] else [])
        return out + [("wait", 1)]

    def do(self, command: tuple) -> Result:
        """Carry one command out, as the top of this file says. Raises ValueError for a command that is not legal."""
        s, room, bench = self.skills, self.skills.room, self.skills.bench
        if not legal(self.observe(), command):
            raise ValueError(f"illegal command {command!r} at tick {bench.tick} in room {room.name}")
        before, since = (bench.tick, s.cell(), tuple(bench.where)), s.ticks
        name = command[0]
        if name == "wait":
            result = s.wait(command[1])
        else:
            k = command[1] if name in ("fetch", "grab") else None
            result = s.walk(room.strip if name == "home" else (command[1],) if name == "go" else room.stands[k])
            if result.done and name == "home":
                result = Result(result.ticks, s.put_down().done, "ok")
            elif result.done and k is not None and (room.items[k].kind == PLAIN or name == "grab" or room.take_early):
                result = Result(result.ticks + (taken := s.take(k)).ticks, taken.done, taken.reason)
            elif result.done and k is not None and room.auto_grab:  # "fetch" of a flask: stand until it wobbles
                s.stand_under(k)
                result = Result(s.ticks - since + (taken := s.take(k)).ticks, taken.done, taken.reason)
        if (bench.tick, s.cell(), tuple(bench.where)) == before:
            result = s.wait(1)  # a command that changes nothing at all costs one tick
        self.history.append((before[0], command, bench.tick))
        return Result(s.ticks - since, result.done, result.reason)


def play(env, skills: Skills, room_number: int, player, unfair: bool = False) -> Game:
    """Play room `room_number` to the end with player(observation) -> a command, or None when it has nothing more to do:
    bench_grid.play in the 3D room. unfair=True shows the player the hidden moments (foresight, an upper reference)."""
    env.reset(seed=room_number)
    skills.start()
    session, bench = Session(skills, unfair), skills.bench
    while not bench.over():
        command = player(session.observe())
        if command is None:
            break
        session.do(command)
    room = skills.room  # a flask still on the bench when the player stops is gone by the end, as the grid version counts
    gone = sum(1 for k, it in enumerate(room.items) if it.kind == FLASK and bench.where[k] in (THERE, GONE)
               and room.hidden[k] + room.wobble <= room.end)
    return Game(bench.score(), bench.caught, bench.caught + gone, session.history, skills.ticks)
