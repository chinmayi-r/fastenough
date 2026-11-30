"""Tests for the grid version of the timed task, chunks 13b and 13c. No simulator: the saved rooms are read.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_timed_grid.py
"""

from fastenough.design.timed_grid import Once, known, load, play, ranged, reflex, shown
from fastenough.tasks.fire.timed_planner import START, moves, plan


def test_a_saved_room_plays_as_the_simulator_played_it():
    board, s = load(0)
    assert s.cell == START and board.origin == (9, 7) and board.offset == (-2, 0) and len(board.cells) == 8
    score, ticks, commands = play(board, s, reflex)
    assert (round(score, 4), ticks, len(commands)) == (0.4839, 314, 8)  # the reflex's row for room 0 in results/tasks/timed_rooms_0


def test_a_future_keeps_what_is_shown_now_and_changes_what_comes_later():
    board, s = load(0)
    other = board.future(s._replace(t=40), [0, 40, 1])
    timed = [k for k in range(8) if board.timed.clocks[k] is not None]
    assert all(other.u[k][40] == board.u[k][40] for k in range(8)) and all(other.u[k][:40] == [0.0] * 40 for k in range(8))
    assert all(other.timed.clocks[k].ends(0) != board.timed.clocks[k].ends(0) for k in timed)
    assert board.future(s._replace(t=40), [0, 40, 1]).u == other.u and board.timed.clocks[timed[0]].ends(0) == load(0)[0].timed.clocks[timed[0]].ends(0)


def test_the_two_planners_beat_the_reflex_and_knowing_the_times_is_worth_something():
    board, s = load(0)
    best = plan(board, s)[0] / sum(board.start)
    exact, ranges, rule = (play(*load(0), agent)[0] for agent in (known, ranged, reflex))
    assert exact == best and exact >= ranges > rule  # replanning at every command changes nothing when all is known
    assert ranged(board, s) in [command for command, _ in moves(board, s, every=True)]


def test_thinking_time_is_charged_before_every_command_or_once():
    free, every = play(*load(0), shown), play(*load(0), shown, charge=30)
    once = play(*load(0), Once(), charge=30)
    assert every[0] < free[0] and every[1] >= 30 * len(every[2])  # 30 ticks stood still before each command
    assert once[0] > every[0]  # charged once, 30 ticks in all, it keeps more than thinking before every command
    board, s = load(0)
    assert Once()(board, s._replace(t=30)) == shown(board, s._replace(t=30))  # the first command is the planner's
