"""Tests added to "people walking through the room" on Dec 8, 2026 for the review's findings on what a player sees
(people_view.py) and on the report (people_report.py, people_cast.py). No simulator, no model. Rooms 0 to 2 are
seen rooms. No test here passes --allow-sweep or --allow-kept-back, so that no test can play a measured room.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_people_review.py
"""

import csv
import dataclasses

from fastenough.design import people_report
from fastenough.design.people_cast import FORESIGHT, STALE, players, seed_of
from fastenough.design.people_grid import do, start
from fastenough.design.people_view import observe
from fastenough.design.people_rooms import make_room
from fastenough.design.people_search import Search


def test_with_the_roster_hidden_the_ids_do_not_tell_that_somebody_is_still_to_come():
    room = make_room(2, roster_shown=False)
    assert [person.enter_tick for person in room.people] == [0, 0, 296, 147, 207, 232]  # not in the roster's order
    at_200 = observe(do(start(room), ("wait", 200)))["people"]
    assert [person["id"] for person in at_200] == [0, 1, 2] and at_200[2]["enter_tick"] == 147  # was 0, 1, 3: a gap
    # the room without the person who comes in last looks the same, to the tick, until she comes in
    fewer = dataclasses.replace(room, people=room.people[:2] + room.people[3:])
    for tick in range(1, 296, 5):
        assert observe(do(start(room), ("wait", tick))) == observe(do(start(fewer), ("wait", tick)))
    assert observe(do(start(room), ("wait", 296))) != observe(do(start(fewer), ("wait", 296)))
    for number in range(3):  # no gap at any tick, and a person keeps their id
        room, who = make_room(number, roster_shown=False), {}
        for tick in range(1, 500, 7):
            people = observe(do(start(room), ("wait", tick)))["people"]
            assert [person["id"] for person in people] == list(range(len(people)))
            for person in people:
                assert who.setdefault(person["id"], person["stops"]) == person["stops"]
        assert len(who) == 6
        shown = observe(start(make_room(number)))["people"]  # with the roster shown: the place in the roster, as before
        assert [person["enter_tick"] for person in shown] == [person.enter_tick for person in room.people]


def test_the_report_refuses_the_measured_rooms_before_any_room_is_made(monkeypatch, capsys):
    def never(*args, **settings):
        raise AssertionError("a refused room was made")

    monkeypatch.setattr(people_report, "make_room", never)
    for first, rooms in ((100, 1), (149, 1), (98, 3), (120, 3)):
        assert people_report.main(["--rooms", str(rooms), "--first-room", str(first)]) == 2
        assert "Refused: rooms 100 to 149 are the measured rooms" in capsys.readouterr().out
    assert people_report.main(["--rooms", "3", "--first-room", "148"]) == 2  # 150 is in it: kept back comes first
    assert "kept back" in capsys.readouterr().out
    assert people_report.main(["--rooms", "50", "--first-room", "100"]) == 2 and "sweep" in capsys.readouterr().out


def test_the_search_s_seed_and_futures_are_switches_and_are_written_as_used(tmp_path, capsys):
    assert seed_of(None, 2) == 2 and seed_of(None, 2, 1) == "2 seed 2"  # no switch: the room number, as before
    assert seed_of("x", 2) == "x room 2" and seed_of("x", 2, 2) == "x room 2 seed 3"
    seen = observe(start(make_room(0)))
    picks = lambda seed: [person.picks for s in Search(seed).pictures(seen) for person in s.room.people]
    assert picks(seed_of(None, 0)) == picks(0) != picks(seed_of(None, 0, 1)) != picks(seed_of(None, 0, 2))
    assert [entry.futures for entry in players(futures=7) if entry.group == "seeds"] == [7, 7, 7]
    out = tmp_path / "trial.csv"
    args = ["--rooms", "1", "--people", "2", "--width", "4", "--futures", "2", "--search-seed", "x", "--out", str(out)]
    assert people_report.main(args) == 0
    text = capsys.readouterr().out
    assert "2 guessed futures, seed 'x room N'" in text and "Step aside: off. Nobody steps aside" in text
    with open(out, newline="", encoding="utf-8") as handle:
        rows = {row["player"]: row for row in csv.DictReader(handle)}
    assert len(rows) == len(players()) and set(next(iter(rows.values()))) == set(people_report.COLUMNS)
    group = [row for row in rows.values() if row["player"].startswith(("The search program", "The same search"))]
    assert [row["search_seed"] for row in group] == ["x room 0", "x room 0 seed 2", "x room 0 seed 3"]
    assert {row["futures"] for row in group} == {"2"} and rows[FORESIGHT]["futures"] == "1"
    blank = (rows["Random play"]["futures"], rows["Random play"]["search_seed"], rows[FORESIGHT]["search_seed"])
    assert blank == ("", "", "")  # a player that draws no guesses has no seed, and a rule counts no futures
    thinkers = [row for name, row in rows.items() if "thinker" in name or name.startswith(STALE)]
    assert len(thinkers) == 4 and {(row["futures"], row["search_seed"]) for row in thinkers} == {("2", "x room 0")}
    sums = [int(row["points"]) for row in group]
    assert f"The search under 3 seeds (the three rows above): lowest sum {min(sums)}, highest sum {max(sums)} of 13" in text


def test_the_report_shows_value_home_the_points_before_the_cut_and_a_robot_that_stands_still(tmp_path, capsys):
    out = tmp_path / "trial.csv"
    args = ["--rooms", "1", "--first-room", "2", "--width", "4", "--step-aside", "--check", "count", "--out", str(out)]
    assert people_report.main(args) == 0
    text = capsys.readouterr().out
    lines = [line for line in text.splitlines() if "By room:" in line]
    assert len(lines) == len(players()) and "Step aside: ON" in text and "checked by 'count'" in text
    assert all("Value brought home by room:" in line and "Points before the cut at 0, by room:" in line for line in lines)
    with open(out, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        before = int(row["value_home"]) - 2 * int(row["contacts"])
        assert int(row["points_before_cut"]) == before and int(row["points"]) == max(0, before)
        assert (row["step_aside"], row["check"], row["room"]) == ("True", "count", "2")
    still = next(row for row in rows if row["player"].startswith("Stands still on the strip for the whole run"))
    keys = ("points", "value_home", "contacts", "commands", "end_tick")
    assert [still[key] for key in keys] == ["0", "0", "0", "1", "500"]  # one command: a wait to the last tick
    # no row can be read as the doc's "LLM alone" but the one that is: the others say so
    named = [row["player"] for row in rows if "LLM alone" in row["player"]]
    assert sum(name.startswith(STALE) for name in named) == 1
    assert sum("Not the doc's 'LLM alone'" in name for name in named) == 3
    assert not any(name.startswith("A thinker") for name in (row["player"] for row in rows))
