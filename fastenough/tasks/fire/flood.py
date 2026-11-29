"""The flood task: water spreads from a leak. Wading is slow, water ruins items, and wet floor does not burn. No simulator.

Like fastenough/tasks/fire/fire.py this file is a grid rule; env.py calls step() once per tick after the fire.
  - One cell starts wet (the leak): a free cell outside the safe strip, drawn from the flood's own stream.
  - Each tick, every wet cell wets each of its 4 neighbours with probability `p_spread`, unless that neighbour is a
    wall, furniture, or burning now. Water never dries.
  - A wet cell never catches fire (FireGrid.step is told which cells are wet). Fire already burning is not put out.
  - The robot moves `slow` times slower while it stands in a wet cell (the base moves 1/slow as far each tick).
  - An item lying in a wet cell loses `drain` of its starting value per tick (as fire does, at its own rate).
So water is a cost (time, value) and a help (it stops the fire), and it keeps changing which route is quickest.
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

    def __post_init__(self) -> None:
        assert 0.0 <= self.p_spread <= 1.0 and self.slow >= 1.0 and 0.0 <= self.drain <= 1.0


class Flood:
    """Which cells are wet. Its random stream is its own, so the fire and the items of a room do not change."""

    def __init__(self, rules: FloodRules = FloodRules(), shape: tuple[int, int] = (16, 15)) -> None:
        self.rules = rules
        self.wet = np.zeros(shape, dtype=bool)
        self.leak: Cell | None = None
        self.rng = np.random.default_rng(0)

    def place(self, floor: list[Cell], room: int) -> Cell:
        """Wet one cell of `floor` (the leak); the same stream then draws every later spread of this room."""
        self.rng = np.random.default_rng([room, 5])  # fire room; items 1; glass 2; alarm 3; wind 4; flood 5
        self.wet[:] = False
        self.leak = floor[int(self.rng.integers(len(floor)))]
        self.wet[self.leak] = True
        return self.leak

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
