"""The people task: someone is in the room and must be brought out. No simulator behind it.

A person is kept as one more item (fastenough/tasks/fire/items.py), numbered after the items, so banking and the
score work as before (score = value banked / value at the start, people included). What differs:
  - A person lies beyond the partition (the half of the room away from the safe strip), on a free cell drawn from
    the people's own stream, and is worth `value` (the items together are worth about 30).
  - Helping a person up takes `pick_ticks` (a pick takes 10). Only with an empty bag; and while the robot has a
    person with it, it picks nothing else.
  - The robot walks `slow` times slower with a person (the base moves 1/slow as far each tick).
  - A person on a burning cell loses `drain` of their value per tick (items: 0.02), so fire hurts people faster.
  - The person is safe once the robot banks in the safe strip, as for items.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Cell = tuple[int, int]


@dataclass(frozen=True)
class PeopleRules:
    """The settings."""

    count: int = 1
    value: float = 12.0  # an item is worth 1 to 8
    drain: float = 0.05
    pick_ticks: int = 20
    slow: float = 2.0
    beyond_door: bool = True  # False: anywhere outside the safe strip

    def __post_init__(self) -> None:
        assert self.count >= 0 and self.value > 0 and 0.0 <= self.drain <= 1.0 and self.pick_ticks >= 1 and self.slow >= 1.0


def place_people(rules: PeopleRules, floor: list[Cell], room: int) -> list[Cell]:
    """The cells of the people of room `room`, drawn from `floor` with the people's own stream."""
    rng = np.random.default_rng([room, 6])  # fire room; items 1; glass 2; alarm 3; wind 4; flood 5; people 6
    n = min(rules.count, len(floor))
    return [floor[q] for q in rng.choice(len(floor), size=n, replace=False)] if n else []
