"""The side step of "people walking through the room": the setting `step_aside` of a Room (people_grid.py).

The task doc, idea 5: "Reflex alone: it steps aside, but it cannot plan a route around where people are going."
step_aside=False (the default) is the task as it was built and reviewed: nobody steps aside. WHETHER THE TASK USES
step_aside=True IS THE OWNER'S CHOICE. THE 3D SIMULATOR CANNOT DO THIS TODAY: it has no moving people and no reflex of
the body. Added on Dec 8, 2026, after the review found the doc's line missing from the build.

The rule with step_aside=True. Like the built-in wait it is the room's, the same for every player; no player
decides it, and a player's copy of the rules plays it too (it is one of the settings shown).
    - A person is about to step into the cell the robot counts as on, at tick T (coming in by a staff door is
      such a step). The robot's body looks for a side cell: an aisle cell beside its own cell (a bay cell is an
      aisle cell; a strip cell is not), the first in the order of robot_tie that is
          free:               nobody is on it at any tick from T - 1 to T + robot_ticks, and
          not on her way:     it is not the cell she steps to next from the robot's cell.
      Two people stepping in on one tick: the side cell must be on the way of neither.
    - With a side cell no contact is counted. The robot counts as on the side cell from tick T. The side step
      takes robot_ticks. Then it steps back the way every robot step is made, behind the built-in wait: not while
      a person is on its old cell or will be on the tick it would arrive. That step takes robot_ticks too. The
      command under way is delayed by all of that and goes on: a wait or a pick stands the ticks it had left, a
      step that was under way is begun again.
    - With no side cell it is a contact, as without the setting: in a dead end, in an aisle whose only other
      cell is the one she walks on to, or when the side step would end after the last tick.
    - While the robot is aside, a person who steps into the side cell is a contact as always: the body does not
      step aside a second time. If the run ends before it can step back, the run ends with it on the side cell.
How it is coded: people_grid.do is the reviewed code for "nobody steps aside" and is left as it was. With
step_aside=True it hands the command to `do_with_side_steps` here, which plays the same rules through `stay`.
A test plays both on the same games with the side cell taken away and asks for the same states.
What is simplified, said plainly: the body is off its cell on the very tick she steps in, however late the robot
got there, and the room knows her next step (as the built-in wait knows it). A real reflex must see her coming.
"""

from __future__ import annotations

from bisect import bisect_right

from fastenough.design.maze_map import beside


def taken(room, cell, t):
    """The built-in wait's test: True if the robot may not start a step into `cell` at tick t (people_grid.py)."""
    at = room.crowd.at
    return (cell in at[t + room.look_ahead] or cell in at[t + room.robot_ticks]
            or (room.first == "robot" and t and cell in at[t - 1]))


def side_cell(room, r, tick):
    """The cell the robot's body steps aside into when a person steps into its cell r at `tick`, or None."""
    crowd, step = room.crowd, room.robot_ticks
    if tick + step > room.run_ticks:
        return None
    coming = [cells for cells, _ in crowd.walks if cells[tick] == r and cells[tick - 1] != r]
    onward = {next((cell for cell in cells[tick:] if cell != r), None) for cells in coming}
    near = dict(beside(r))
    for direction in room.robot_tie:
        side = near[direction]
        if (side in room.maze.roll and side not in onward
                and not any(side in crowd.at[t] for t in range(tick - 1, tick + step + 1))):
            return side
    return None


def aside(room, r, side, tick):
    """The robot is on `side` from `tick`, lets the person pass and steps back to r.
    Returns (the tick it is on its cell again, that cell, contacts on the side cell). The cell is r, or `side`
    when the run ended before it could step back; the tick is then the last tick."""
    crowd, end, step = room.crowd, room.run_ticks, room.robot_ticks
    tie = 0 if room.tie_in_time == "contact" else 1
    t = tick + step  # the side step is made
    while t + step <= end and taken(room, r, t):
        t = min(t + room.wait_ticks, end)
    if t + step > end:
        return end, side, crowd.stepped_into(side, tick, end)
    return t + step, r, crowd.stepped_into(side, tick, t + step - tie)


def stay(room, r, after, upto):
    """The robot counts as on cell r later than tick `after` and not later than `upto`.
    Returns (contacts, None) when it is on r all that time. When its body steps aside at a tick T in that time:
    (contacts until then and while aside, (T, tick, cell)), where from `tick` on it is on `cell` again as
    `aside` gives them."""
    crowd = room.crowd
    ticks, hits = crowd.into.get(r, ()), 0
    for tick in sorted(set(ticks[bisect_right(ticks, after):bisect_right(ticks, upto)])):
        side = side_cell(room, r, tick)
        if side is None:
            hits += crowd.stepped_into(r, tick - 1, tick)  # nowhere to go: a contact for each person stepping in
        else:
            back, cell, more = aside(room, r, side, tick)
            return hits + more, (tick, back, cell)
    return hits, None


def stand(room, r, t, ticks):
    """The robot stands on cell r for `ticks` from tick t, or until the run ends; a side step delays it.
    Returns (tick, cell, contacts, done): done is False if the run ended before all the ticks were stood."""
    hits = 0
    while True:
        upto = min(t + ticks, room.run_ticks)
        more, moved = stay(room, r, t, upto)
        hits += more
        if moved is None:
            return upto, r, hits, upto == t + ticks
        ticks -= moved[0] - t  # the ticks left when the body stepped aside are stood after it is back
        t, cell = moved[1:]
        if cell != r:  # the run ended while it was aside
            return t, cell, hits, False


def do_with_side_steps(s, command):
    """people_grid.do for a room with step_aside=True: the state after `command`, which must be legal."""
    room, (kind, arg) = s.room, command
    end, step = room.run_ticks, room.robot_ticks
    t, r, bag, home, hits = s.t, s.robot, s.bag, s.home, s.contacts
    ticks = arg  # of a "wait"
    if kind != "wait":
        strip, arrived = room.maze.on_strip, True
        tie = 0 if room.tie_in_time == "contact" else 1  # "clear": a step in on the tick the robot leaves is not counted
        for cell in room.maze.way(r, room.items[arg][0] if kind == "fetch" else arg, room.robot_tie):
            stepped = False
            while t + step <= end and not stepped:
                wait = taken(room, cell, t)  # the built-in wait: stand wait_ticks, then look again
                upto = min(t + room.wait_ticks, end) if wait else t + step
                more, moved = stay(room, r, t, upto if wait else upto - tie)
                hits += more
                if moved is None:
                    t, stepped = upto, not wait
                elif moved[2] != r:  # the run ended while the body was aside
                    return s._replace(t=moved[1], robot=moved[2], bag=bag, home=home, contacts=hits)
                else:  # the body is back on its cell: the step is begun again
                    t = moved[1]
            if not stepped:  # out of time
                arrived = False
                break
            r = cell
            if bag and r in strip:  # items count the moment the robot steps onto the strip
                home, bag = tuple(sorted(home + bag)), ()
        if arrived and kind != "fetch":
            return s._replace(t=t, robot=r, bag=bag, home=home, contacts=hits)
        if arrived and t + room.pick_ticks <= end:
            t, r, more, picked = stand(room, r, t, room.pick_ticks)
            hits += more
            if picked:
                return s._replace(t=t, robot=r, bag=tuple(sorted(bag + (arg,))), home=home, contacts=hits)
        ticks = end - t  # out of time: the robot stands where it is until the last tick
    t, r, more, _ = stand(room, r, t, ticks)
    return s._replace(t=t, robot=r, bag=bag, home=home, contacts=hits + more)
