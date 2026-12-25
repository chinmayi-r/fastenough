"""The grid version of "people walking through the room": the rules. Pure Python, no simulator, no AI model.

The task is idea 5 of results/tasks_dec08/doc_ideas_B.md (its part 12 lists every setting). A robot fetches eight
items from a maze of aisles one cell wide and carries them to the safe strip, while people work the same aisles.
How people walk is in people_walk.py; what a player sees, and `play`, are in people_view.py. Time is in ticks,
10 ticks = 1 second.

Commands, each a pair. A command runs to its end and is never interrupted; the player is asked again only then.
    ("fetch", k)     walk the shortest way to item k, then pick it
    ("home", door)   walk the shortest way to one of the strip's two doors
    ("go", corner)   walk the shortest way to one of the four ring corners (people_walk.places)
    ("wait", n)      stand for n ticks. The paper's command is ("wait", 10); other lengths are a thinker's thought.

THE SETTINGS. Every convention is a named setting of a Room. The defaults:
    people (make_room)   6 people in a run; 2, 4 and 8 are the other levels (the paper's first setting was 4)
    roster_shown=True    True: every person is shown from tick 0 with entry tick, entry door, list and exit door.
                         False: a person is shown only from their entry tick on.
    contact_cost=2       points taken off for each contact
    pick_range=(20, 60)  a person's pick lasts a whole number of ticks from 20 to 60, each as likely; shown as a range
    pick_step=1          pick lengths are multiples of this many ticks. 2: the paper helper's script, whose clock
                         went in steps of 0.2 s, so that a pick that has run 2.0 s lasts at least 2.2 s, not 2.1 s.
    robot_tie="NESW"     which of two equally short ways the robot walks: the first direction in the string
    people_tie="NESW"    the same for every person. Shown, so a person's way can be counted from their list.
    first="people"       who has stepped already when the robot looks. "people": a cell that a person leaves on the
                         tick the robot starts a step is free. "robot": it still counts as taken, the robot waits.
    tie_in_time="contact"  a person steps into a cell on the very tick the robot steps out of it. "contact": that
                         is a contact (a tie is NOT clear, as in the maze task). "clear": it is not (the paper).
    wait_ticks=2         how long the robot's built-in wait stands before it tries again (see below)
    look_ahead=0         the built-in wait asks whether a person is on the next cell `look_ahead` ticks from now,
                         and on the tick the robot would arrive. 0: now, the paper's words. 2: the paper helper's
                         script, which let the robot start toward a cell that a person leaves within 0.2 s.
    step_aside=False     False: NOBODY STEPS ASIDE; A HEAD-ON MEETING IN AN AISLE IS A CONTACT (see below).
                         True: the robot's body steps aside by itself where it can. The rule is in
                         people_aside.py. The simulator cannot do it today; whether the task uses it is the owner's choice.
    robot_ticks=4 (one cell), pick_ticks=10, person_ticks=6 (one cell), run_ticks=500, bag=3
                         person_ticks must be above robot_ticks: the built-in wait looks at the next cell now and
                         on the tick the robot would arrive, and a quicker person could cross it between the looks.
Rules with no setting, written here so that none is silent:
    - Nobody steps aside; a head-on meeting in an aisle is a contact. The robot stands behind the built-in wait
      because her cell is taken, she walks into the robot's cell, and they pass through each other at the cost
      of one contact. A person never waits for the robot and never walks round it. (step_aside=True changes
      this for the robot's body only, and only where a side cell is free.)
    - The robot's built-in wait, the same for every player: it does not start a step into a cell where a person
      is now (see look_ahead) or will be on the tick it would arrive. It stands wait_ticks and tries again,
      inside the command. A walk can so stand behind a person until the run ends. The wait is the room's, not
      the player's: it knows where every person truly is and steps next, also one who is about to come in by a
      staff door while the roster is hidden. Under first="robot" the test of the cell just left is skipped at
      tick 0, when nobody has moved yet.
    - A contact: a person steps into the cell the robot is on. The person squeezes past, the cost is taken off the
      score and the run goes on. Robot and person may then share the cell; only the step in counts. People never
      enter the strip, so there is no contact there. Two people stepping in on one tick are two contacts.
      Coming in by a staff door on which the robot stands is a step in, and a contact.
    - The robot counts as on the cell it is leaving for all the ticks of a step, and on the next cell from the
      tick the step ends.
    - Items count the moment the robot steps onto any strip cell. A step or pick that would end after the last
      tick is not made: the robot stands until the run ends. One that ends exactly on the last tick counts.
    - A pick takes pick_ticks standing on the item's cell; the item is in the bag when they have passed.
    - Only an item on the floor may be fetched, and not with a full bag. "home" and "go" to the robot's own cell
      are refused. "wait" has no upper limit: one long wait ends the run. The run does not end early.
    - Score: value on the strip at the end, less contact_cost for each contact, not below 0, divided by the value
      of all items.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from fastenough.design.maze_map import maze_of
from fastenough.design.people_aside import do_with_side_steps
from fastenough.design.people_walk import Crowd, places

RULES = ("robot_ticks", "pick_ticks", "person_ticks", "wait_ticks", "look_ahead", "contact_cost", "pick_range",
         "pick_step", "roster_shown", "robot_tie", "people_tie", "first", "tie_in_time", "step_aside")


@dataclass(frozen=True)
class Room:
    """One room. `items` maps an item's number k to (cell, value). `people` is a tuple of people_walk.Person."""
    rows: tuple
    items: dict
    robot: tuple
    people: tuple = ()
    bag: int = 3
    robot_ticks: int = 4
    pick_ticks: int = 10
    person_ticks: int = 6
    run_ticks: int = 500
    wait_ticks: int = 2
    contact_cost: int = 2
    pick_range: tuple = (20, 60)
    roster_shown: bool = True
    robot_tie: str = "NESW"
    people_tie: str = "NESW"
    first: str = "people"
    tie_in_time: str = "contact"
    look_ahead: int = 0
    pick_step: int = 1
    step_aside: bool = False

    def __post_init__(self):
        letters = lambda order: sorted(order) == sorted("NESW")
        if not (letters(self.robot_tie) and letters(self.people_tie) and self.first in ("people", "robot")
                and self.tie_in_time in ("contact", "clear") and self.wait_ticks >= 1
                and 0 <= self.look_ahead <= self.robot_ticks and self.person_ticks > self.robot_ticks >= 1
                and self.step_aside in (True, False)
                and 1 <= self.pick_range[0] <= self.pick_range[1] and self.pick_step >= 1
                and not any(end % self.pick_step for end in self.pick_range)):
            raise ValueError("a setting has a value that is not listed at the top of people_grid.py")
        crowd = Crowd(self.rows, self.people, self.person_ticks, self.people_tie, self.run_ticks)
        object.__setattr__(self, "crowd", crowd)  # where everybody is at every tick; follows from the fields above

    @property
    def maze(self):
        return maze_of(self.rows)

    @property
    def corners(self):
        return places(self.rows)[0]


class State(NamedTuple):
    """One moment of a run. bag and home hold item numbers, sorted. People are not in it: they follow from t."""
    room: Room
    t: int
    robot: tuple
    bag: tuple = ()
    home: tuple = ()
    contacts: int = 0


def start(room):
    return State(room, 0, room.robot)


def over(s):
    return s.t >= s.room.run_ticks


def on_floor(s):
    """The numbers of the items not picked yet."""
    return sorted(k for k, item in s.room.items.items() if item[0] is not None and k not in s.bag and k not in s.home)


def problem(s, command):
    """Why `command` may not be given in state s, or None when it may."""
    if over(s):
        return "the run is over"
    if not (isinstance(command, tuple) and len(command) == 2):
        return "a command is a pair such as ('home', (0, 1))"
    kind, arg = command
    if kind == "home":
        return None if arg in s.room.maze.doors and arg != s.robot else "home takes a door, not the robot's own cell"
    if kind == "go":
        return None if arg in s.room.corners and arg != s.robot else "go takes a ring corner, not the robot's own cell"
    if kind == "fetch":
        if len(s.bag) >= s.room.bag:
            return "the bag is full"
        return None if arg in on_floor(s) else "fetch takes the number of an item on the floor"
    if kind == "wait":
        return None if isinstance(arg, int) and arg >= 1 else "wait takes a whole number of ticks, 1 or more"
    return "the commands are fetch, home, go and wait"


def do(s, command, check=True):
    """The state after `command` has run to its end: the one function that advances the robot.
    A command that is not legal raises ValueError (check=False skips the test, for a search that lists legal ones)."""
    why = problem(s, command) if check else None
    if why:
        raise ValueError(f"{command!r}: {why}")
    room, (kind, arg) = s.room, command
    if room.step_aside:  # the same rules with the side step: people_aside.py. Below: "nobody steps aside"
        return do_with_side_steps(s, command)
    crowd, end, step, look = room.crowd, room.run_ticks, room.robot_ticks, room.look_ahead
    t, r, bag, home, hits = s.t, s.robot, s.bag, s.home, s.contacts
    if kind == "wait":
        stand = arg
    else:
        at, strip = crowd.at, room.maze.on_strip
        tie = 0 if room.tie_in_time == "contact" else 1  # "clear": a step in on the tick the robot leaves is not counted
        before = room.first == "robot"
        for cell in room.maze.way(r, room.items[arg][0] if kind == "fetch" else arg, room.robot_tie):
            while t + step <= end and (cell in at[t + look] or cell in at[t + step]
                                       or (before and t and cell in at[t - 1])):
                upto = min(t + room.wait_ticks, end)  # the built-in wait
                hits += crowd.stepped_into(r, t, upto)
                t = upto
            if t + step > end:
                break
            hits += crowd.stepped_into(r, t, t + step - tie)
            t, r = t + step, cell
            if bag and r in strip:  # items count the moment the robot steps onto the strip
                home, bag = tuple(sorted(home + bag)), ()
        else:  # the walk was made to its end
            if kind == "fetch" and t + room.pick_ticks <= end:
                hits += crowd.stepped_into(r, t, t + room.pick_ticks)
                return State(room, t + room.pick_ticks, r, tuple(sorted(bag + (arg,))), home, hits)
            if kind != "fetch":
                return State(room, t, r, bag, home, hits)
        stand = end - t  # out of time: the robot stands where it is until the last tick
    upto = min(t + stand, end)
    return State(room, upto, r, bag, home, hits + crowd.stepped_into(r, t, upto))


def points(s):
    """Value on the strip less contact_cost for each contact, not below 0."""
    return max(0, sum(s.room.items[k][1] for k in s.home) - s.room.contact_cost * s.contacts)


def score(s):
    """Points divided by the value of all the room's items."""
    return points(s) / sum(item[1] for item in s.room.items.values())
