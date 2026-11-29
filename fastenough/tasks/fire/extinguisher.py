"""The extinguisher task: one extinguisher lies on the floor. Spraying puts fire out for good. No simulator behind it.

Like fastenough/tasks/fire/glass.py this file knows only cells and ticks; env.py asks it once per tick.
  - The extinguisher lies on one free cell outside the safe strip, drawn from its own stream; with `near_start`
    (the default) only cells within 2 of the robot's start are drawn from.
  - Taking it takes `take_ticks`, from its cell or one next to it. It does not go in the bag: the robot can carry
    it and items at once.
  - A spray, aimed at a cell at most `reach` cells away (in both directions), takes `spray_ticks` and puts out every
    burning cell within `radius` of that cell (a 5 x 5 square with radius 2, the default). With `source_burns` (the
    default since Nov 26) the cell where the fire started is never put out, and a cell put out is floor again: it no
    longer hurts or drains what is on it, but it can catch fire again. So a spray buys time and opens routes; it
    cannot end the fire. Without it (the first setting) a cell put out is BURNT for good, still counted as burnt floor
    for the episode's end, and one spray at the start could put the whole fire out (TASKS.md section 8).
  - There are `charges` sprays. The robot stands still while taking or spraying.
The fire now depends on what the robot does, which the planners of the fire task do not model.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fastenough.tasks.fire.fire import BURNING, BURNT, NORMAL

Cell = tuple[int, int]


@dataclass(frozen=True)
class ExtinguisherRules:
    """The settings."""

    charges: int = 3
    take_ticks: int = 5
    spray_ticks: int = 8
    reach: int = 2  # aim at a cell this many cells away at most
    radius: int = 2  # put out this square around the cell aimed at (5 x 5; Nov 26, was 1: TASKS.md section 6)
    near_start: bool = True  # it lies within 2 cells of the robot's start, so taking it costs little (Nov 26, was False)
    source_burns: bool = True  # the fire's first cell is never put out, and cells put out can burn again (Nov 26)

    def __post_init__(self) -> None:
        assert self.charges >= 0 and self.take_ticks >= 1 and self.spray_ticks >= 1 and self.reach >= 0 and self.radius >= 0


class Extinguisher:
    """Where the extinguisher is, whether the robot holds it, the charges left, and the job under way."""

    def __init__(self, rules: ExtinguisherRules = ExtinguisherRules()) -> None:
        self.rules = rules
        self.cell: Cell = (0, 0)
        self.held = False
        self.charges = rules.charges
        self.job: str | None = None  # "take" or "spray"
        self.target: Cell | None = None  # the cell a spray is aimed at
        self.left = 0
        self.put_out = 0  # cells put out this episode

    def place(self, floor: list[Cell], room: int) -> None:
        rng = np.random.default_rng([room, 7])  # fire room; items 1; glass 2; alarm 3; wind 4; flood 5; people 6
        self.cell = floor[int(rng.integers(len(floor)))]
        self.held, self.charges, self.job, self.target, self.left, self.put_out = False, self.rules.charges, None, None, 0, 0

    @staticmethod
    def _within(a: Cell, b: Cell, r: int) -> bool:
        return abs(a[0] - b[0]) <= r and abs(a[1] - b[1]) <= r

    def can_take(self, here: Cell) -> bool:
        return not self.held and self.job is None and self._within(here, self.cell, 1)

    def start_take(self, here: Cell) -> bool:
        if not self.can_take(here):
            return False
        self.job, self.left = "take", self.rules.take_ticks
        return True

    def can_spray(self, here: Cell, target: Cell) -> bool:
        return self.held and self.charges > 0 and self.job is None and self._within(here, target, self.rules.reach)

    def start_spray(self, here: Cell, target: Cell) -> bool:
        if not self.can_spray(here, target):
            return False
        self.job, self.target, self.left = "spray", target, self.rules.spray_ticks
        return True

    def tick(self, fire_state: np.ndarray, source: Cell | None = None) -> None:
        """One tick of the job in hand. On its last tick the extinguisher is in hand, or the fire is out (but at
        `source`, the fire's first cell, with `source_burns`)."""
        if self.job is None:
            return
        self.left -= 1
        if self.left > 0:
            return
        if self.job == "take":
            self.held = True
        else:
            (ti, tj), r = self.target, self.rules.radius
            nx, ny = fire_state.shape
            for i in range(max(0, ti - r), min(nx, ti + r + 1)):
                for j in range(max(0, tj - r), min(ny, tj + r + 1)):
                    if fire_state[i, j] == BURNING:
                        if self.rules.source_burns and (i, j) == source:
                            continue
                        fire_state[i, j] = NORMAL if self.rules.source_burns else BURNT
                        self.put_out += 1
            self.charges -= 1
        self.job, self.target, self.left = None, None, 0
