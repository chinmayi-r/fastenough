"""The grid version of the fire room's tasks (rooms_grid.py) and their planner (rooms_planner.py).

No test here starts the simulator: the grid version is held to the simulator's stored rows (Liane's
results/tasks/all_tasks_rooms_0, played in kinder), and the planner to the fire task's own planner.
"""

import csv
from pathlib import Path

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire import rooms_play
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session
from fastenough.research.fire.run_tasks import VARIANT
from fastenough.tasks.fire import gate
from fastenough.tasks.fire import planner as fire_planner
from fastenough.tasks.fire.thinkers import follow as fire_follow

STORED = Path(__file__).resolve().parents[1] / "results" / "tasks" / "all_tasks_rooms_0"
COMPOSED = STORED.parent / "composed"  # the rows of combo, burst and lockdown (played in kinder on Dec 1)


def stored(task: str, rooms: range) -> dict:
    rows = {}
    for path in sorted(STORED.glob(f"{task}_0*.csv")) + sorted(COMPOSED.glob(f"{task}_0*.csv")):
        with path.open(newline="") as f:
            rows.update({(int(r["room"]), r["agent"]): r for r in csv.DictReader(f) if int(r["room"]) in rooms})
    return rows


@pytest.mark.parametrize("task", ["fire", "alarm", "glass", "wind", "flood", "people", "extinguisher", "burst", "lockdown", "combo"])
def test_the_board_plays_the_simulators_episodes(task):
    world, rooms = rooms_grid.make(task), range(3)
    want = stored(task, rooms)
    for room in rooms:
        for agent in ("random", "reflex", VARIANT[task]):
            if (room, agent) in want:
                row, sim = rooms_play.play(task, room, agent, world), want[room, agent]
                assert (row["score"], row["ticks"], row["health"], row["commands"]) == (
                    float(sim["score"]), int(sim["ticks"]), float(sim["health"]), int(sim["commands"])), (task, room, agent)


def test_the_door_waits_for_the_whole_base():
    """Alarm room 36. Until Dec 2 the door shut on the back of the reflex as it walked out of the doorway, held it, and
    the run ended on 0.2667 (A124). With Liane's fix the door waits for the whole base and the same reflex banks
    0.8333, with the board's hold rule in or out."""
    assert rooms_play.play("alarm", 36, "reflex")["score"] == 0.8333
    free = rooms_grid.Room("alarm", trap=False)
    free.reset(seed=0)
    assert rooms_play.play("alarm", 36, "reflex", (free, rooms_grid.Skills(free)))["score"] == 0.8333


def test_a_slowed_step_takes_the_ticks_the_planner_counts():
    """One step between two cells, each dry or wet, driven in the room with the water held still: the ticks it takes
    are rooms_planner.step_ticks. 4 dry to dry, 8 wet to wet, 6 where one of the two is wet (A125 after the fix)."""
    env, skills = rooms_grid.make("flood")
    env.flood.step = lambda *args, **kwargs: 0  # the water does not spread in this test
    slow = env.fl.flood.slow
    for wet_from, wet_to in ((False, False), (True, True), (False, True), (True, False)):
        env.reset(seed=0)
        skills.start()
        here = skills.cell()
        a, b = (here[0], here[1] + 1), (here[0], here[1] + 2)
        skills.walk(lambda c: c == a)  # onto a cell's centre first: the robot starts off centre
        env.flood.wet[:] = False
        env.flood.wet[a], env.flood.wet[b] = wet_from, wet_to
        since = skills.ticks
        assert skills._drive(b)
        assert skills.ticks - since == rooms_planner.step_ticks(slow if wet_from else 1.0, slow if wet_to else 1.0), (wet_from, wet_to)


def test_on_the_fire_task_the_search_finds_what_the_fire_planner_finds():
    env, skills = rooms_grid.make("fire")
    for room in (0, 2):
        env.reset(seed=room)
        skills.start()
        best, commands, _ = rooms_planner.plan(rooms_planner.seen_now(skills), rooms_planner.state_of(skills))
        theirs = fire_planner.plan(*fire_planner.board_from(skills))
        assert best == pytest.approx(theirs[0])
        assert [c[:2] for c in commands] == [tuple(x for x in c[:2] if x is not None) for c in theirs[1]]


def test_the_true_tables_are_the_rooms_own_fire():
    env, skills = rooms_grid.make("wind")
    spare = rooms_grid.Room("wind")
    spare.reset(seed=4)
    burn, _, _ = rooms_planner.true_tables(spare)
    env.reset(seed=4)
    skills.start()
    skills.wait(60)
    lit = {c for c, tick in burn.items() if tick <= 60}
    assert lit == set(skills.fire.burning_cells())


@pytest.mark.parametrize("task, room", [("flood", 12), ("flood", 39), ("people", 0)])
def test_told_the_future_the_plan_counts_every_command_as_the_room_plays_it(task, room):
    """The planner told the future, command by command: the tick and the health the plan counted for its first command
    are the tick and the health the room is at after it. Until Dec 18 they were not (the start beside the centre, the
    walk skill's own way, health charged to the cell being entered), and in flood rooms 12 and 39 the planner lost its
    whole bag: 0.0 where it now banks 0.9171 and 0.9655."""
    env, skills = rooms_grid.make(task)
    spare = rooms_grid.Room(task)
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    tables, session, commands_done = rooms_planner.true_tables(spare), Session(skills), 0
    while not skills.over:
        seen, state = rooms_planner.seen_true(skills, tables), rooms_planner.state_of(skills)
        _, commands, _ = rooms_planner.plan(seen, state, 20000)
        if not commands:
            break
        counted = rooms_planner.act(seen, state, commands[0])
        assert follow(session, seen, state, commands[0]).done, (task, room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (task, room, commands[0])
        commands_done += 1
    assert commands_done >= 5 and skills.score() > 0.8


@pytest.mark.parametrize("room", [0, 4, 9])
def test_given_the_real_fire_the_fire_planner_counts_every_command_as_the_room_plays_it(room):
    """The fire task's own planner (tasks/fire/planner.py), its board given the real fire: the tick and the health it
    counts for its first action are the room's after it. Before Dec 18, with gate.py's old counting, 58 of 85 commands
    agreed on rooms 0 to 9 (the first of every room was 2 ticks off, 17 were 2 to 8 health off)."""
    import copy
    env, skills = rooms_grid.make("fire")
    spare = rooms_grid.Room("fire")
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    burn, done = rooms_planner.true_tables(spare)[0], 0
    while not skills.over:
        believed, state = skills.believe()
        world = gate.build(believed.task, dict(burn), believed.cells, believed.values, believed.start)
        _, actions, _ = fire_planner.plan(world, state)
        if not actions:
            break
        counted = copy.copy(state)
        assert fire_planner.act(world, counted, actions[0])
        assert fire_follow(skills, world, copy.copy(state), actions[0]).done, (room, actions[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (room, actions[0])
        done += 1
    assert done >= 5 and skills.score() > 0.85
