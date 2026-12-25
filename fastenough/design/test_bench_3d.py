"""The falling object: the rules one tick at a time (fastenough/tasks/bench/rules.py) against the grid version
(bench_grid.step), and the 3D room against the grid version, room by room (bench_3d.check).

The first test needs no simulator. The second builds the 3D room (about 3 s) and plays rooms 0 to 2 with random play,
the reflex rules, both planner settings and the cheat planner in both worlds (about 90 s); skip it with
-k "not simulator". The last test holds the search-step counter (bench_search.Steps) to the stored rows: rooms 0 to 2
of both planner settings and the cheat planner give the stored score, ticks, commands and digest with the counter on,
and the count is positive and the same on two runs (about 30 s, grid version only).
Run: PYTHONPATH=. python -m pytest -p no:cacheprovider -q fastenough/design/test_bench_3d.py
"""

import pytest

from pathlib import Path

from fastenough.design.bench_3d import AGENTS, check, digest, one, rows_of
from fastenough.design.bench_grid import State, THERE, example_room, make_room, play, step
from fastenough.design.bench_players import short_rule
from fastenough.tasks.bench.rooms import nearest, path
from fastenough.tasks.bench.rules import Bench

A, C, P, HOME = 0, 2, 5, ("home",)


def by_ticks(bench: Bench, cell: tuple, command: tuple) -> tuple:
    """The command carried out one tick at a time through rules.py, as the 3D room's session does: (cell, tick)."""
    room, name = bench.room, command[0]
    if name == "wait":
        for _ in range(command[1]):
            bench.pass_tick()
        return cell, bench.tick
    k = command[1] if name in ("fetch", "grab") else None
    goals = room.strip if name == "home" else (command[1],) if name == "go" else room.stands[k]
    for cell in path(room.floor, cell, nearest(room.floor, cell, goals)[1]):
        for _ in range(room.step):
            bench.pass_tick()
    if name == "home":
        bench.put_down(cell)
    elif k is not None:
        if name == "fetch" and room.items[k].kind == "flask":
            while bench.where[k] == THERE and bench.since(k) is None and not bench.over():
                bench.pass_tick()
        if bench.start(k, cell):
            while bench.job is not None and not bench.over():
                bench.pass_tick()
    return cell, bench.tick


def test_the_rules_one_tick_at_a_time_equal_the_grid_version_command_by_command():
    room = example_room()
    line = [("fetch", P), ("go", (3, 1)), ("wait", 20), ("fetch", A), HOME, ("grab", C), ("wait", 100), HOME, ("fetch", 9), HOME]
    bench, cell, state = Bench(room), room.start, State(0, room.start, (THERE,) * 10)
    for command in line:
        state = step(room, state, command)
        cell, tick = by_ticks(bench, cell, command)
        assert (tick, cell, tuple(bench.where)) == state, command
    assert bench.score() == pytest.approx(6 / 24) and bench.where[A] == "saved" and bench.where[C] == "wasted"


def test_in_the_simulator_rooms_0_to_2_give_the_same_score_ticks_and_commands_as_the_grid_version():
    bad = check(range(3), AGENTS, verbose=False)
    assert bad == [], [(room, agent, {k: (a[k], b[k]) for k in ("score", "ticks", "commands", "log")}) for room, agent, a, b in bad]


def test_a_row_carries_the_commands_as_a_digest():
    row = one(None, 0, "short_rule")
    assert row["world"] == "board" and row["commands"] == 138 and row["ticks"] == 363 and row["score"] == 0.4
    assert row["log"] == digest(play(make_room(0), short_rule).commands) and len(row["log"]) == 12


def test_compare_and_lead_read_rows_back(tmp_path):
    import csv  # pylint: disable=import-outside-toplevel

    from fastenough.design.bench_3d import COLUMNS, compare, lead  # pylint: disable=import-outside-toplevel

    def write(name, rows):
        with (tmp_path / name).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        return tmp_path / name

    a = write("a.csv", [one(None, r, "fair_simple") for r in range(3)])
    b = write("b.csv", [one(None, r, "fair_simple") for r in range(3)])
    c = write("c.csv", [one(None, r, "short_rule") for r in range(3)])
    assert compare(a, b) == [] and compare(a, c) == [(0, 0), (1, 0), (2, 0)]  # rooms 0 to 2: 0.60/0.40, 0.375/0.875, equal, equal
    assert lead(c, a).startswith("3 rooms: planner 0.683, reflex rule 0.583, lead +0.100 [")


def test_the_step_counter_changes_no_decision_and_counts_the_same_twice():
    stored = Path(__file__).parent / "results" / "bench_3d"
    for agent in ("planner_a", "planner_b", "cheat_planner"):
        kept = rows_of(stored / f"{agent}_grid_rooms_0.csv")
        for room in range(3):
            first, second = one(None, room, agent), one(None, room, agent)
            for key in ("score", "ticks", "commands", "log"):
                assert first[key] == kept[(room, 0)][key], (agent, room, key, first[key], kept[(room, 0)][key])
            assert 0 < first["steps_max"] <= first["steps_total"], (agent, room, first["steps_max"], first["steps_total"])
            assert (first["steps_max"], first["steps_total"]) == (second["steps_max"], second["steps_total"]), (agent, room)
    rule = one(None, 0, "short_rule")
    assert (rule["steps_max"], rule["steps_total"]) == (0, 0)
