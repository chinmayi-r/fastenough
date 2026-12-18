"""What a player of "people walking through the room" may see, its copy of the rules, and one run of a room.
The rules are in people_grid.py.

Shown: the map, the items, the bag, what is on the strip, the contacts so far, and of every person shown their
entry tick and door, exit door, list of stops, the cell they are on, the lengths of the picks they have FINISHED
(the paper: a pick's length is revealed when that person walks on), and how long a pick under way has run.
Hidden: the length of every pick that is under way or to come; only the range is shown, under "rules". With
roster_shown=False also every person who has not come in yet, and how many there are.

A person's "id": with the roster shown, their place in the roster. With the roster hidden, their place in the
order of coming in (the earlier place in the roster first among people who come in on one tick), so that the
ids shown are always 0, 1, 2, ... with no gap, and no id tells that somebody is still to come. A person keeps
their id for the whole run. (Until Dec 8, 2026 the id was the roster place under a hidden roster too, and a gap
gave away a person still to come: the review's finding.)
"""

from __future__ import annotations

from fastenough.design.people_grid import RULES, Room, State, do, on_floor, over, problem, start
from fastenough.design.people_walk import Person, places

PERSON_KEYS = ("id", "enter_tick", "enter_door", "exit_door", "stops", "cell", "picks_done", "picking_for")


def ids(room):
    """The id shown of every person, by their place in the roster (see the top of this file)."""
    if room.roster_shown:
        return list(range(len(room.people)))
    by_entry = sorted(range(len(room.people)), key=lambda number: (room.people[number].enter_tick, number))
    return [by_entry.index(number) for number in range(len(room.people))]


def _shown(room, t, number, person, shown_id):
    """What is shown of one person at tick t. No pick length that is still to come or under way."""
    cells, begins = room.crowd.walks[number]
    times = list(zip(begins, person.picks))
    running = [t - begin for begin, pick in times if begin <= t < begin + pick]
    return {"id": shown_id, "enter_tick": person.enter_tick, "enter_door": person.enter_door,
            "exit_door": person.exit_door, "stops": person.stops, "cell": cells[t],
            "picks_done": tuple(pick for begin, pick in times if begin + pick <= t),  # shown once they walk on
            "picking_for": running[0] if running else None}


def observe(s):
    """What a player may see, as a plain dict: the map, the items on the floor as {k: (cell, value)}, the bag and
    the strip as {k: value}, the contacts so far, and of every person shown (see roster_shown) the keys of
    PERSON_KEYS: entry tick and door, exit door, list of stops, the cell they are on now (None: not in the room),
    the lengths of the picks they have finished, and how long a pick under way has run. It holds no length of a
    pick that is under way or to come; the range is under "rules". With the roster hidden it holds nothing about a
    person who has not come in, not even how many are to come: the people are listed and numbered in the order
    they came in (`ids`)."""
    room, maze = s.room, s.room.maze
    people = [_shown(room, s.t, number, person, shown_id)
              for shown_id, number, person in sorted(zip(ids(room), range(len(room.people)), room.people))
              if room.roster_shown or person.enter_tick <= s.t]
    return {"tick": s.t, "run_ticks": room.run_ticks, "robot": s.robot, "contacts": s.contacts,
            "bag": {k: room.items[k][1] for k in s.bag}, "bag_size": room.bag,
            "home": {k: room.items[k][1] for k in s.home},
            "items": {k: room.items[k] for k in on_floor(s)}, "people": people,
            "map": room.rows, "doors": list(maze.doors), "corners": list(room.corners),
            "staff_doors": list(places(room.rows)[1]), "rules": {name: getattr(room, name) for name in RULES}}


def imagine(obs, guess="mid", people=None):
    """A state in a copy of the rules built from an observation alone, for a player to try commands on with `do`.
    The copy holds the people shown, and every pick length that is not shown is filled in by `guess`:
    "lo", "mid" or "hi" (the least, the middle and the most the pick can still last: a pick that has run e ticks
    lasts at least e + 1), or a function (person's id, stop number, least, most) -> ticks. A guess is rounded
    down to a length the room can have (pick_step).
    people: UNFAIR, for the foresight reference only: the true people as unfair_people gives them."""
    rules = obs["rules"]
    (low, high), step = rules["pick_range"], rules["pick_step"]
    pick = {"lo": lambda who, stop, least, most: least, "hi": lambda who, stop, least, most: most,
            "mid": lambda who, stop, least, most: (least + most) // 2}.get(guess, guess)

    def filled(p):
        done = len(p["picks_done"])
        running = max(low, (p["picking_for"] or 0) + 1)
        running += -running % step
        least = lambda n: running if n == done else low
        fit = lambda n, ticks: ticks - (ticks - least(n)) % step
        guessed = tuple(fit(n, pick(p["id"], n, least(n), high)) for n in range(done, len(p["stops"])))
        return Person(p["enter_tick"], p["enter_door"], p["stops"], p["picks_done"] + guessed, p["exit_door"])

    items = dict(obs["items"])
    items.update({k: (None, value) for k, value in {**obs["bag"], **obs["home"]}.items()})
    crowd = tuple(filled(p) for p in obs["people"]) if people is None else tuple(people)
    room = Room(obs["map"], items, obs["robot"], crowd, obs["bag_size"], run_ticks=obs["run_ticks"], **rules)
    return State(room, obs["tick"], obs["robot"], tuple(sorted(obs["bag"])), tuple(sorted(obs["home"])), obs["contacts"])


def unfair_people(room):
    """UNFAIR: every person of the room with their true pick lengths. No fair player may be given this."""
    return room.people


def legal(obs, command):
    """True if `command` may be given by a player that sees `obs`."""
    return problem(imagine(obs), command) is None


def play(room, player, log=None):
    """One run. `player` maps an observation to a command and is asked only when the last command has ended.
    log: a list to which (observation, command, state after) is added for every command. Returns the last state."""
    s = start(room)
    while not over(s):
        obs = observe(s)
        command = player(obs)
        s = do(s, command)
        if log is not None:
            log.append((obs, command, s))
    return s
