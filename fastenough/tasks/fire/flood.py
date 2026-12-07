"""The flood task: water spreads from a leak. Wading is slow, water ruins items, and wet floor does not burn. No simulator.

Like fastenough/tasks/fire/fire.py this file is a grid rule; env.py calls step() once per tick after the fire.
  - One cell starts wet (the leak): a free cell outside the safe strip, drawn from the flood's own stream.
  - Each tick, every wet cell wets each of its 4 neighbours with probability `p_spread`, unless that neighbour is a
    wall, furniture, or burning now. Water never dries.
  - A wet cell never catches fire (FireGrid.step is told which cells are wet). Fire already burning is not put out.
  - The robot moves `slow` times slower while it stands in a wet cell (the base moves 1/slow as far each tick).
  - An item lying in a wet cell loses `drain` of its starting value per tick (as fire does, at its own rate).
So water is a cost (time, value) and a help (it stops the fire), and it keeps changing which route is quickest.
With `onset` = (earliest, latest) the pipe bursts at a hidden tick in that range instead (the burst task, Dec 1):
until then no cell is wet and the robot is told nothing about water; the leak's cell and the tick are drawn from a
stream of their own ([room, 6]), so the fire, the items and the flood task's draws do not change.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fastenough.tasks.fire.fire import BLOCKED, BURNING

Cell = tuple[int, int]


@dataclass(frozen=True)
class FloodRules:
    """The settings."""

    p_spread: float = 0.02  # per wet neighbour per tick; the fire's is 0.015
    slow: float = 2.0  # walking in water takes this many times as long
    drain: float = 0.01  # share of its starting value an item in water loses per tick (fire: 0.02)
    in_safe_strip: bool = True  # False: the water stops at the safe strip
    onset: tuple | None = None  # (earliest, latest): the pipe bursts at a hidden tick in this range; None: wet at reset

    def __post_init__(self) -> None:
        assert 0.0 <= self.p_spread <= 1.0 and self.slow >= 1.0 and 0.0 <= self.drain <= 1.0
        assert self.onset is None or 0 <= self.onset[0] <= self.onset[1]


class Flood:
    """Which cells are wet. Its random stream is its own, so the fire and the items of a room do not change."""

    def __init__(self, rules: FloodRules = FloodRules(), shape: tuple[int, int] = (16, 15)) -> None:
        self.rules = rules
        self.wet = np.zeros(shape, dtype=bool)
        self.leak: Cell | None = None
        self.rng = np.random.default_rng(0)
        self.start_at = 0  # the tick the water starts (0: at reset)
        self.floor: list[Cell] = []  # where a leak may be (kept so a planner can redraw an unseen burst)

    def place(self, floor: list[Cell], room: int) -> Cell:
        """Wet one cell of `floor` (the leak); the same stream then draws every later spread of this room."""
        self.rng = np.random.default_rng([room, 5])  # fire room; items 1; glass 2; alarm 3; wind 4; flood 5; burst 6
        self.wet[:] = False
        self.floor = list(floor)
        self.leak = floor[int(self.rng.integers(len(floor)))]
        self.start_at = 0
        if self.rules.onset is not None:
            burst = np.random.default_rng([room, 6])
            self.leak = floor[int(burst.integers(len(floor)))]
            self.start_at = int(burst.integers(self.rules.onset[0], self.rules.onset[1] + 1))
        if self.start_at == 0:
            self.wet[self.leak] = True
        return self.leak

    def started(self, tick: int) -> bool:
        """Has the water started by `tick`? Always True without an onset."""
        return tick >= self.start_at

    def burst(self, tick: int) -> bool:
        """Wet the leak if the pipe bursts at `tick`. Returns True on that tick."""
        if self.start_at > 0 and tick == self.start_at and not self.wet[self.leak]:
            self.wet[self.leak] = True
            return True
        return False

    def step(self, state: np.ndarray, dry: np.ndarray | None = None) -> int:
        """One tick of spread over the fire grid's `state`; `dry` marks cells water may not enter. Returns new wet cells."""
        w = self.wet
        k = np.zeros(w.shape, dtype=np.int8)
        k[1:, :] += w[:-1, :]
        k[:-1, :] += w[1:, :]
        k[:, 1:] += w[:, :-1]
        k[:, :-1] += w[:, 1:]
        p = 1.0 - (1.0 - self.rules.p_spread) ** k
        draws = self.rng.random(w.shape)
        new = (~w) & (k > 0) & (draws < p) & (state != BLOCKED) & (state != BURNING)
        if dry is not None:
            new &= ~dry
        self.wet |= new
        return int(new.sum())

    def is_wet(self, cell: Cell | None) -> bool:
        return cell is not None and bool(self.wet[cell])

    def cells(self) -> list[Cell]:
        return [tuple(int(v) for v in ij) for ij in np.argwhere(self.wet)]
