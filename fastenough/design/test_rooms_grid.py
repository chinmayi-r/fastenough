"""The grid version of the fire room's tasks (rooms_grid.py) and their planner (rooms_planner.py).

No test here starts the simulator: the grid version is held to the simulator's stored rows (Liane's
results/tasks/all_tasks_rooms_0, played in kinder), and the planner to the fire task's own planner.
"""

import csv
from pathlib import Path

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.run_tasks import VARIANT
from fastenough.tasks.fire import planner as fire_planner

STORED = Path(__file__).resolve().parents[1] / "research" / "fire" / "results" / "tasks" / "all_tasks_rooms_0"


def stored(task: str, rooms: range) -> dict:
    rows = {}
    for path in sorted(STORED.glob(f"{task}_0*.csv")):
        with path.open(newline="") as f:
            rows.update({(int(r["room"]), r["agent"]): r for r in csv.DictReader(f) if int(r["room"]) in rooms})
    return rows


@pytest.mark.parametrize("task", ["fire", "alarm", "glass", "wind", "flood", "people", "extinguisher"])
def test_the_board_plays_the_simulators_episodes(task):
    world, rooms = rooms_grid.make(task), range(3)
    want = stored(task, rooms)
    for room in rooms:
        for agent in ("random", "reflex", VARIANT[task]):
            if (room, agent) in want:
                row, sim = rooms_grid.play(task, room, agent, world), want[room, agent]
                assert (row["score"], row["ticks"], row["health"], row["commands"]) == (
                    float(sim["score"]), int(sim["ticks"]), float(sim["health"]), int(sim["commands"])), (task, room, agent)


def test_the_shut_door_holds_a_robot_it_shut_on_as_the_simulator_does():
    """Alarm room 36 in kinder: the reflex is walking out of the doorway when the door shuts, its home is refused as
    blocked at tick 114 and it ends on 0.2667. With the hold left out the same reflex banks 0.8333."""
    assert rooms_grid.play("alarm", 36, "reflex")["score"] == 0.2667
    free = rooms_grid.Room("alarm", trap=False)
    free.reset(seed=0)
    assert rooms_grid.play("alarm", 36, "reflex", (free, rooms_grid.Skills(free)))["score"] == 0.8333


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
