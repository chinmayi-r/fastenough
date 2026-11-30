"""Tests for the settings table of the timed task. No simulator: the saved rooms are read.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_timed_settings.py
"""

from fastenough.design import timed_grid
from fastenough.design.timed_settings import NOW, SETTINGS, one, use
from fastenough.tasks.fire import timed


def test_the_first_row_is_the_task_as_it_is():
    try:
        assert use(SETTINGS["as the task is now"]) == timed.TimedRules() and dict(timed.KINDS) == NOW
        assert one((0, {}, "reflex", 0)) == timed_grid.play(*timed_grid.load(0), timed_grid.reflex)[0]
    finally:
        use({})


def test_a_setting_changes_the_lengths_and_the_mix_and_is_undone_by_the_next():
    try:
        rules = use({"bake": (60, 40, 20), "mix": (("bake", 4), ("ferment", 3)), "sigma": 0.25})
        assert timed.KINDS["bake"].lengths == (60, 40, 20) and timed.KINDS["bake"].stops == "pick"
        assert timed.KINDS["ferment"] == NOW["ferment"] and rules.clock.sigma == 0.25 and rules.mix == (("bake", 4), ("ferment", 3))
        board, _ = timed_grid.load(0, rules)
        assert sorted(board.timed.kinds).count("bake") == 4 and sorted(board.timed.kinds).count("plain") == 1
        use({})
        assert dict(timed.KINDS) == NOW  # the next setting starts from the task's own kinds
    finally:
        use({})
