"""People walking through the room (CR's task 14) in the 3D room: the maze's floors and items (env.py), no cart, and
six people who walk fixed routes. Not the fire room's "people" task (a person to bring out).

The rules are the grid version's (fastenough/design/people_grid.py), written here one tick at a time (`Walkers`),
with the people's timelines from people_walk.Crowd, worked out from the room alone before the run:
  - A person stands on a square for person_ticks and is then on the next: no in-between. People never enter the strip.
  - The robot's built-in wait: it does not start a step into a square where a person is now (look_ahead) or will be
    on the tick it would arrive; it stands wait_ticks and tries again, inside the command (run_command).
  - A contact: a person steps into the square the robot counts as on (the one it is leaving, for all the ticks of a
    step; under tie_in_time="contact" the arrival tick counts the old square, under "clear" nothing). The person
    squeezes past, contact_cost comes off the score, the run goes on. In the picture the boxes pass through each other.
  - A pick is pick_ticks standing; a step or a pick that would end after the last tick is not made and the robot
    stands until the run ends. Items count the moment the robot arrives on a strip square. The run ends at tick
    run_ticks only. Score: value on the strip less contact_cost a contact, not below 0, over the value of all items.
step_aside=True (people_aside.py) is not built here: the 3D room refuses such a room.
What is drawn: a person is an orange box the room moves square to square at the person's ticks; six by default.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pybullet_helpers.geometry import Pose, set_pose
from pybullet_helpers.utils import create_pybullet_block
from relational_structs import Object, ObjectCentricState, Type

from fastenough.tasks.maze import people_rooms, rooms
from fastenough.tasks.maze.env import TYPE_FEATURES, UNDER, MazeConfig, MazeLab3DEnv, ObjectCentricMazeLab3DEnv
from fastenough.tasks.maze.people_rooms import RULES
from fastenough.tasks.maze.people_walk import places
from fastenough.tasks.maze.rules import stand
from fastenough.tasks.maze.skills import Result, Session, Skills

WalkerType, ContactsType = Type("Walker"), Type("Contacts")
TYPE_FEATURES[WalkerType] = ["x", "y", "present"]  # a person's square's centre; present 0 before they come in and once gone
TYPE_FEATURES[ContactsType] = ["contacts"]
MOST_PEOPLE = 8  # the largest level (people_rooms.LEVELS)


class Walkers:
    """The state of one run in one room, kept in squares and ticks, with the same face as rules.Chase for the room."""

    def __init__(self, people_room) -> None:
        if people_room.step_aside:
            raise ValueError("step_aside is not built in the 3D room (people_aside.py: the simulator cannot do it)")
        self.people_room, self.crowd, self.maze = people_room, people_room.crowd, people_room.maze
        items = {k: (cell, value, 0) for k, (cell, value) in people_room.items.items()}
        self.room = rooms.Room(people_room.rows, items, people_room.robot, None, people_room.bag, run_ticks=people_room.run_ticks,
                               robot_ticks=people_room.robot_ticks, pick_ticks=people_room.pick_ticks, robot_tie=people_room.robot_tie)
        self.t, self.robot, self.follower = 0, people_room.robot, None
        self.bag, self.home, self.contacts = (), (), 0
        self.caught = self.blocked = False  # never: the room has no cart
        self.picking, self.left = None, 0

    def state(self) -> tuple:
        """The fields of people_grid.State after the room: (t, robot, bag, home, contacts)."""
        return (self.t, self.robot, self.bag, self.home, self.contacts)

    def over(self) -> bool:
        return self.t >= self.room.run_ticks

    def on_floor(self) -> list:
        return sorted(k for k, item in self.people_room.items.items() if item[0] is not None and k not in self.bag and k not in self.home)

    def problem(self, command):
        """Why `command` may not be given now, or None when it may (people_grid.problem, word for word)."""
        if self.over():
            return "the run is over"
        if not (isinstance(command, tuple) and len(command) == 2):
            return "a command is a pair such as ('home', (0, 1))"
        kind, arg = command
        if kind == "home":
            return None if arg in self.maze.doors and arg != self.robot else "home takes a door, not the robot's own cell"
        if kind == "go":
            return None if arg in self.people_room.corners and arg != self.robot else "go takes a ring corner, not the robot's own cell"
        if kind == "fetch":
            if len(self.bag) >= self.room.bag:
                return "the bag is full"
            return None if arg in self.on_floor() else "fetch takes the number of an item on the floor"
        if kind == "wait":
            return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
        return "the commands are fetch, home, go and wait"

    def begin_command(self) -> None:
        pass

    def start_pick(self, k: int) -> bool:
        self.picking, self.left = k, self.room.pick_ticks
        return True

    def tick(self, arrive=None) -> None:
        """One tick passes. arrive: the square the robot's step ends on at this tick (None: it stands on its square)."""
        if self.over():
            return
        before, room = self.t, self.people_room
        self.t += 1
        if arrive is None or room.tie_in_time == "contact":  # a step in on the tick the robot leaves: a contact, or clear
            self.contacts += self.crowd.stepped_into(self.robot, before, self.t)
        if arrive is not None:
            self.robot = arrive
            if self.bag and arrive in self.maze.on_strip:
                self.home, self.bag = tuple(sorted(self.home + self.bag)), ()
        if self.picking is not None:
            self.left -= 1
            if self.left == 0:
                self.bag, self.picking = tuple(sorted(self.bag + (self.picking,))), None

    def points(self) -> int:
        return max(0, sum(self.room.items[k][1] for k in self.home) - self.people_room.contact_cost * self.contacts)


def run_command(game: Walkers, command, step) -> str:
    """people_grid.do spelt out in ticks through step(cell, last), as rules.run_command: the walk with the built-in
    wait, then the pick; out of time, the robot stands to the end. Returns "ok", "over", or "refused"."""
    kind, arg = command
    room, crowd, end = game.people_room, game.crowd, game.room.run_ticks
    if kind == "wait":
        for _ in range(arg):
            if game.over():
                break
            step(None, False)
        return "ok"
    size, look, before = room.robot_ticks, room.look_ahead, room.first == "robot"
    target = room.items[arg][0] if kind == "fetch" else arg
    for cell in game.maze.way(game.robot, target, room.robot_tie):
        while game.t + size <= end and (cell in crowd.at[game.t + look] or cell in crowd.at[game.t + size]
                                        or (before and game.t and cell in crowd.at[game.t - 1])):
            for _ in range(min(game.t + room.wait_ticks, end) - game.t):  # the built-in wait
                step(None, False)
        if game.t + size > end:
            break
        for i in range(size):
            step(cell, i == size - 1)
        if game.robot != cell:
            return "refused"
    else:
        if kind != "fetch":
            return "ok"
        if game.t + room.pick_ticks <= end:
            game.start_pick(arg)
            while game.picking is not None and not game.over():
                step(None, False)
            return "ok"
    stand(game, step)
    return "over"


@dataclass(frozen=True)
class PeopleConfig:
    """What reset(seed=n) hands to people_rooms.make_room."""
    people: int = 6
    bag: int = 3
    settings: tuple = ()  # pairs: roster_shown, contact_cost, pick_range, pick_step, robot_tie, people_tie, first, tie_in_time, ...


class ObjectCentricPeopleLab3DEnv(ObjectCentricMazeLab3DEnv):
    """The maze room with people in place of the cart."""

    def __init__(self, num_cubes: int = 0, people_config: PeopleConfig = PeopleConfig(), **kwargs) -> None:
        super().__init__(num_cubes=num_cubes, maze_config=MazeConfig(called=0, bag=people_config.bag, follower=False), **kwargs)
        self.pc = people_config
        self._walker_ids = [create_pybullet_block((1.0, 0.55, 0.1, 1.0), (0.06, 0.06, 0.15), self.physics_client_id) for _ in range(MOST_PEOPLE)]
        self._walker_objs = [Object(f"walker_{k:02d}", WalkerType) for k in range(MOST_PEOPLE)]
        self._contacts = Object("contacts", ContactsType)

    def make_game(self, number: int) -> tuple:
        game = Walkers(people_rooms.make_room(number, None, self.pc.people, self.pc.bag, **dict(self.pc.settings)))
        return game.room, game

    def score(self) -> float:
        return self.game.points() / sum(item[1] for item in self.room.items.values())

    def _show_pieces(self) -> None:
        super()._show_pieces()
        walks, cid = self.game.crowd.walks, self.physics_client_id
        for n, body in enumerate(self._walker_ids):
            cell = walks[n][0][self.game.t] if n < len(walks) else None
            x, y = self.plan.centre(cell) if cell is not None else (0.0, 0.0)
            set_pose(body, Pose((x, y, 0.15 if cell is not None else UNDER)), cid)

    def _get_obs(self):
        obs, walks = super()._get_obs(), self.game.crowd.walks
        for n, obj in enumerate(self._walker_objs):
            cell = walks[n][0][self.game.t] if n < len(walks) else None
            x, y = self.plan.centre(cell) if cell is not None else (0.0, 0.0)
            obs.data[obj] = np.array([x, y, cell is not None], dtype=float)
        obs.data[self._contacts] = np.array([self.game.contacts], dtype=float)
        return obs

    def _set_object_states(self, obs) -> None:
        super()._set_object_states(obs)
        self.game.contacts = int(round(float(obs.data[self._contacts][0])))
        self._show_pieces()


class PeopleLab3DEnv(MazeLab3DEnv):
    """gymnasium wrapper of people walking."""

    def __init__(self, num_cubes: int = 0, people_config: PeopleConfig = PeopleConfig(), **kwargs) -> None:
        super(MazeLab3DEnv, self).__init__(num_cubes=num_cubes, people_config=people_config, **kwargs)  # pylint: disable=bad-super-call

    def _create_object_centric_env(self, *args, **kwargs) -> ObjectCentricPeopleLab3DEnv:
        return ObjectCentricPeopleLab3DEnv(*args, **kwargs)

    def _get_constant_object_names(self, exemplar_state: ObjectCentricState) -> list[str]:
        return super()._get_constant_object_names(exemplar_state) + sorted(o.name for o in exemplar_state if o.type == WalkerType) + ["contacts"]

    def _create_env_markdown_description(self) -> str:
        return ("The maze room with eight items on the shelf places and people who walk fixed routes through the aisles. "
                "The robot carries items to the strip; a person stepping into its square costs points.")


def shown(room, t: int, number: int, shown_id: int) -> dict:
    """What is shown of one person at tick t (people_view._shown, word for word): no pick length still to come."""
    person, (cells, begins) = room.people[number], room.crowd.walks[number]
    times = list(zip(begins, person.picks))
    running = [t - begin for begin, pick in times if begin <= t < begin + pick]
    return {"id": shown_id, "enter_tick": person.enter_tick, "enter_door": person.enter_door, "exit_door": person.exit_door,
            "stops": person.stops, "cell": cells[t], "picks_done": tuple(pick for begin, pick in times if begin + pick <= t),
            "picking_for": running[0] if running else None}


class PeopleSkills(Skills):
    """People walking's commands (fetch, home, go, wait) and the grid version's observation (people_view.observe)."""

    def do(self, command) -> Result:
        why = self.game.problem(command)
        if why:
            raise ValueError(f"{command!r}: {why}")
        since = self.ticks
        status = run_command(self.game, command, self._toward)
        return Result(self.ticks - since, status == "ok", status)

    def observe(self) -> dict:
        game, room, maze = self.game, self.game.people_room, self.game.maze
        if room.roster_shown:
            ids = list(range(len(room.people)))
        else:
            by_entry = sorted(range(len(room.people)), key=lambda n: (room.people[n].enter_tick, n))
            ids = [by_entry.index(n) for n in range(len(room.people))]
        people = [shown(room, game.t, n, shown_id) for shown_id, n, person in sorted(zip(ids, range(len(room.people)), room.people))
                  if room.roster_shown or person.enter_tick <= game.t]
        return {"tick": game.t, "run_ticks": room.run_ticks, "robot": game.robot, "contacts": game.contacts,
                "bag": {k: room.items[k][1] for k in game.bag}, "bag_size": room.bag,
                "home": {k: room.items[k][1] for k in game.home},
                "items": {k: room.items[k] for k in game.on_floor()}, "people": people,
                "map": room.rows, "doors": list(maze.doors), "corners": list(room.corners),
                "staff_doors": list(places(room.rows)[1]), "rules": {name: getattr(room, name) for name in RULES}}


class PeopleSession(Session):
    """The view from outside: observe, the menu (random_play's options), do."""

    def menu(self, obs: dict | None = None) -> list:
        obs = obs or self.observe()
        out = [("fetch", k) for k in sorted(obs["items"])] if len(obs["bag"]) < obs["bag_size"] else []
        out += [("home", door) for door in obs["doors"] if door != obs["robot"]]
        return out + [("go", corner) for corner in obs["corners"] if corner != obs["robot"]] + [("wait", 10)]

    def check(self, command) -> str:
        try:
            kind, arg = command
            return self.skills.game.problem((kind, tuple(arg) if kind in ("home", "go") else arg)) or ""
        except (TypeError, ValueError):
            return "a command is a pair such as ('home', (0, 1))"

    def do(self, command) -> Result:
        reason = self.check(command)
        if reason:
            result = Result(self.skills.do(("wait", 1)).ticks if not self.skills.game.over() else 0, False, "illegal: " + reason)
        else:
            kind, arg = command
            result = self.skills.do((kind, tuple(arg) if kind in ("home", "go") else arg))
        self.history.append((command, result))
        return result
