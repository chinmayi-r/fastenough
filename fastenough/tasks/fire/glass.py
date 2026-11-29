"""The glass task: broken glass (or small Lego pieces) on the floor. It hurts to walk on. No simulator behind it.

Like firelab/items.py this file knows only grid cells and ticks; firelab/env.py asks it once per tick.
  - `count` cells of the floor have pieces on them. With `doorway` (the default) the cells of the doorway come
    first, so the robot cannot walk around them to reach the far half of the room; the rest are drawn per room
    from their own random stream, so room `room` has the same fire and the same items as in the fire task.
  - Each time the robot steps onto a cell with pieces it loses `damage` health. Standing on it does not hurt
    again; stepping off and back on does. At health 0 the episode ends and the bag is lost, as in fire.
  - A sweep clears one cell of pieces. It takes `sweep_ticks` and is done from that cell or one next to it
    (`reach`, as for a pick). While sweeping the robot stands still. Swept pieces are gone for the episode.
  - So the robot can walk around the pieces (longer), sweep them (ticks), or step on them (health).
The pieces never move, burn or block the fire.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GlassRules:
    """The settings."""

    count: int = 12  # cells with pieces
    damage: float = 15.0  # health lost per step onto a cell with pieces (fire: 2 per tick, so one step is 7.5 ticks in fire)
    sweep_ticks: int = 6  # a little shorter than a pick (10)
    reach: int = 1  # sweep from this many cells away: 1 = the cell itself and the 8 around it
    in_safe_strip: bool = False  # True: pieces may also lie in the safe strip
    doorway: bool = True  # pieces on every cell of the doorway the robot can stand on (Nov 25: without them the
    # robot just walks around the glass and the task is the fire task; TASKS.md section 4)


Cell = tuple[int, int]


class Glass:
    """Which cells have pieces, and the one sweep the robot is in the middle of."""

    def __init__(self, rules: GlassRules = GlassRules()) -> None:
        self.rules = rules
        self.placed: list[Cell] = []  # every cell that had pieces at reset, in a fixed order (the state's objects)
        self.cells: set[Cell] = set()  # the cells that still have pieces
        self.job: Cell | None = None  # the cell being swept
        self.left = 0  # ticks until the sweep is done
        self.steps_on = 0  # times the robot stepped onto pieces this episode
        self.swept = 0

    def place(self, floor: list[Cell], room: int, first: list[Cell] = ()) -> None:
        """Put pieces on `count` distinct cells: the cells of `first` (the doorway), then cells drawn from `floor`."""
        rng = np.random.default_rng([room, 2])  # fire: default_rng(room); items: [room, 1]; alarm: [room, 3]
        first = sorted(set(first))[: self.rules.count]
        rest = [c for c in floor if c not in first]
        n = min(self.rules.count - len(first), len(rest))
        drawn = [rest[q] for q in rng.choice(len(rest), size=n, replace=False)] if n > 0 else []
        self.placed = sorted(first + drawn)
        self.cells = set(self.placed)
        self.job, self.left, self.steps_on, self.swept = None, 0, 0, 0

    def has(self, cell: Cell | None) -> bool:
        return cell in self.cells

    def entered(self, before: Cell | None, after: Cell | None) -> float:
        """Health lost by moving from cell `before` to cell `after` this tick."""
        if after == before or after not in self.cells:
            return 0.0
        self.steps_on += 1
        return self.rules.damage

    def in_reach(self, here: Cell) -> list[Cell]:
        r = self.rules.reach
        return sorted(c for c in self.cells if abs(c[0] - here[0]) <= r and abs(c[1] - here[1]) <= r)

    def start_sweep(self, here: Cell, target: Cell | None = None) -> bool:
        """Begin sweeping `target`, or the first cell with pieces in reach. False if busy or nothing is in reach."""
        near = self.in_reach(here)
        if self.job or not near or (target is not None and target not in near):
            return False
        self.job, self.left = (near[0] if target is None else target), self.rules.sweep_ticks
        return True

    def tick(self) -> None:
        """One tick of the sweep in hand; on its last tick the pieces are gone."""
        if self.job is None:
            return
        self.left -= 1
        if self.left <= 0:
            self.cells.discard(self.job)
            self.swept += 1
            self.job, self.left = None, 0
