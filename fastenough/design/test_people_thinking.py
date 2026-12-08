"""Tests for thinking time in "people walking through the room" (people_thinking.py): what a thought is charged,
that a slow thinker plans for where it will be when its answer comes, and that a stored command is checked before
it is given. No simulator, no model. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_people_thinking.py
"""

import pytest

from fastenough.design.people_grid import do, points, start
from fastenough.design.people_view import legal, observe, play
from fastenough.design.people_rooms import example_room, make_room
from fastenough.design.people_search import Search, next_checked
from fastenough.design.people_thinking import MODES, charged

A, B, C, D, E, F, G, H = range(8)  # the example room's items by the paper's letters
TOP, BOTTOM, THINK = (0, 1), (0, 7), ("wait", 30)


class Scripted:
    """In place of a Search: it hands out the listed plans in turn and writes down every question put to it.
    risk: in how many futures every command is said to meet a person now."""

    def __init__(self, plans, risk=0):
        self.plans, self.risk, self.asked = [list(plan) for plan in plans], risk, []

    def plan(self, obs, after=(), pause=0):
        self.asked.append((obs["tick"], tuple(after), pause))
        return self.plans.pop(0) if self.plans else []

    def met(self, obs, command):
        return self.risk


def run(room, player, until=500):
    """Play until the first ask at tick `until` or later. Returns (the state then, [(tick of the ask, command)])."""
    s, played = start(room), []
    while s.t < min(until, room.run_ticks):
        played.append((s.t, player(observe(s))))
        s = do(s, played[-1][1])
    return s, played


def test_a_standing_thinker_pays_a_thought_before_every_command_and_its_plan_knows_it():
    search = Scripted([[(("fetch", A), 0), (("fetch", G), 0)], [(("home", TOP), 0)]])
    _, played = run(example_room(people=()), charged(search, 30, "stand"))
    assert played[:4] == [(0, THINK), (30, ("fetch", A)), (76, THINK), (106, ("home", TOP))]  # one command a thought
    # each plan was made from what was seen when the thought began, for the moment it ends, with later pauses counted
    assert search.asked[:2] == [(0, (THINK,), 30), (76, (THINK,), 30)]
    at_end = Scripted([[(("fetch", A), 0)]])
    run(example_room(people=()), charged(at_end, 30, "stand", sees="end"))
    assert at_end.asked[0] == (30, (), 30)  # the maze task's rule: asked when the thought ends
    real = run(example_room(), charged(Search("example"), 30, "stand"))[1]
    assert [command for _, command in real[:3:2]] == [THINK, THINK] and real[1][1] != THINK
    with pytest.raises(ValueError):
        charged(search, 30, "sprint")


def test_charged_per_plan_a_thinker_thinks_only_at_news_or_when_its_plan_is_used_up():
    search = Scripted([[(("fetch", A), 0), (("fetch", G), 0), (("home", TOP), 0)]])
    _, played = run(example_room(people=()), charged(search, 30, "stand", per="plan"))
    assert played[:5] == [(0, THINK), (30, ("fetch", A)), (76, ("fetch", G)), (106, ("home", TOP)), (134, THINK)]
    assert search.asked[0] == (0, (THINK,), 0)
    news = Scripted([[(("fetch", A), 0), (("fetch", G), 0), (("home", TOP), 0)], [(("fetch", G), 0), (("home", TOP), 0)]])
    _, played = run(example_room(), charged(news, 30, "stand", per="plan"))
    # person 2's pick ended at tick 48, while the robot fetched A: news, so it stands and thinks again, at A
    assert played[:4] == [(0, THINK), (30, ("fetch", A)), (76, THINK), (106, ("fetch", G))]
    assert news.asked[1] == (76, (THINK,), 0)


def test_a_strip_thinker_thinks_on_the_strip_only_and_goes_home_when_its_plan_is_used_up():
    search = Scripted([[(("fetch", A), 0)], [(("fetch", D), 0), (("home", BOTTOM), 0)]])
    _, played = run(example_room(people=()), charged(search, 30, "strip_only"))
    assert played[:6] == [(0, THINK), (30, ("fetch", A)), (76, ("home", TOP)), (100, THINK), (130, ("fetch", D)),
                          (164, ("home", BOTTOM))]  # with the plan used up in the aisles it walked home to think


def test_a_walking_thinker_plans_for_where_it_will_be_when_the_answer_comes():
    old = [(("fetch", A), 0), (("fetch", G), 0), (("fetch", H), 0), (("home", TOP), 0)]
    search = Scripted([old, [(("home", BOTTOM), 0)]])
    _, played = run(example_room(), charged(search, 30, "keep_walking"))
    # tick 76: news (person 2 walked on at 48). The question is put at once and the robot goes on with G, which
    # ends at 106, 30 ticks later: the answer is for the state after G and is used there, not at 76 and not at H.
    assert search.asked[1] == (76, (("fetch", G),), 0)
    assert played[:4] == [(0, THINK), (30, ("fetch", A)), (76, ("fetch", G)), (106, ("home", BOTTOM))]
    slow = Scripted([old, [(("home", BOTTOM), 0)]])
    _, played = run(example_room(), charged(slow, 100, "keep_walking"))
    assert slow.asked[1][:2] == (146, (("fetch", G), ("fetch", H), ("home", TOP)))  # 10 s: three commands still to do
    assert [command for _, command in played[2:5]] == [("fetch", G), ("fetch", H), ("home", TOP)]


def test_a_stored_command_is_checked_before_it_is_given():
    obs = observe(start(example_room()))
    line = [(("fetch", A), 0), (("fetch", G), 0)]
    assert next_checked(Scripted([], risk=0), line, obs) == ("fetch", A) and len(line) == 1
    assert next_checked(Scripted([], risk=1), line, obs) is None and line == []  # worse than planned: all dropped
    assert next_checked(Scripted([], risk=1), [(("fetch", A), 1)], obs) == ("fetch", A)  # no worse than planned
    assert next_checked(Scripted([], risk=0), [(("go", (5, 5)), 0)], obs) is None  # not legal
    # a walking thinker whose old plan fails the check gives up the answer too, and idles: it waits on the strip
    risky = Scripted([[(("fetch", A), 0), (("fetch", G), 0), (("home", TOP), 0)], [(("fetch", C), 0)]])
    player, room = charged(risky, 30, "keep_walking"), example_room()
    _, played = run(room, lambda obs: (setattr(risky, "risk", int(obs["tick"] >= 76)), player(obs))[1])
    given = [command for _, command in played]
    assert given[2] == ("home", TOP) and ("fetch", G) not in given and ("fetch", C) not in given
    # the real search: under the truth a fetch that meets person 2 is counted, and a plan that did not count it is dropped
    truth = Search("x", truth=example_room().people)
    assert truth.met(obs, ("fetch", B)) == 1 and next_checked(truth, [(("fetch", B), 0)], obs) is None


def test_no_thinker_s_commands_change_when_the_hidden_pick_lengths_change():
    other = tuple(person._replace(picks=tuple(80 - pick for pick in person.picks)) for person in example_room().people)
    for mode in MODES:
        for roster in (True, False):
            one = run(example_room(roster_shown=roster), charged(Search("test"), 10, mode), until=48)[1]
            two = run(example_room(people=other, roster_shown=roster), charged(Search("test"), 10, mode), until=48)[1]
            assert len(one) >= 2 and one == two, mode  # every ask before tick 48, when the first pick of either room ends


def test_every_thinker_gives_only_legal_commands_on_rooms_0_to_2_and_never_scores_above_13():
    for number in range(3):
        room = make_room(number)
        for mode in MODES:
            for think in (30, 100):
                log = []
                end = play(room, charged(Search(number), think, mode), log)
                assert all(legal(obs, command) for obs, command, _ in log), (number, mode, think)
                assert end.t == 500 and 0 <= points(end) <= 13
