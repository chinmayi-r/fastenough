"""The wind task: the fire spreads faster downwind, and the wind turns at a time the robot is not told. No simulator.

Like fastenough/tasks/fire/alarm.py this file knows only ticks and directions; env.py asks it once per tick and
hands its factors to FireGrid.step.
  - Each room draws a starting direction (east, west, north or south: the way the fire is pushed), a hidden tick
    in [earliest, latest] at which the wind turns, and the new direction (one of the other three). The range is
    part of the rules; the tick and the new direction are not shown until the turn.
  - A burning cell ignites its downwind neighbour with p * strength, its upwind neighbour with p / strength, and
    the two side neighbours with p. With strength 1 the fire is exactly the fire task's (the same draws).
  - The robot always sees the direction the wind blows now (smoke, a flag).
  - Options added Nov 26 because the first settings barely changed the score: `sideways` scales p for the two side
    neighbours, and `ember` is the chance per tick that a burning cell throws an ember `jump` cells downwind (over
    walls and the partition), lighting a cell there. Embers are drawn from the wind's own stream, so the fire's draws
    stay the fire task's.
So the fast question is which items are about to burn, and the slow one is what to do before the wind turns.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# The four directions in FireGrid.step's order: the way the fire moves into a cell (+i is east, +j is north).
DIRECTIONS = ("east", "west", "north", "south")
VECTORS = {"east": (1, 0), "west": (-1, 0), "north": (0, 1), "south": (0, -1)}
OPPOSITE = {"east": "west", "west": "east", "north": "south", "south": "north"}


@dataclass(frozen=True)
class WindRules:
    """The settings."""

    strength: float = 3.0  # downwind p is multiplied by this, upwind p divided by it
    earliest: int = 100  # the wind turns at a tick drawn uniformly from these, both included
    latest: int = 300
    turns: bool = True  # False: the wind keeps its first direction all episode
    sideways: float = 1.0  # p for the two side neighbours is multiplied by this
    ember: float = 0.01  # chance per burning cell per tick of an ember landing `jump` cells downwind (Nov 26: 0 barely
    # changed the score; 0.01 costs the reflex -0.09, TASKS.md section 6)
    jump: int = 3

    def __post_init__(self) -> None:
        assert self.strength >= 1.0 and 0 <= self.earliest <= self.latest
        assert self.sideways >= 0.0 and 0.0 <= self.ember <= 1.0 and self.jump >= 1


class Wind:
    """One room's wind: the first direction, when it turns, and where to."""

    def __init__(self, rules: WindRules = WindRules()) -> None:
        self.rules = rules
        self.first, self.then, self.turn_at = "east", "north", rules.latest
        self.rng = np.random.default_rng(0)
        self.embers = 0  # cells lit by embers this episode

    def place(self, room: int) -> None:
        """Draw from the wind's own stream. Fire: default_rng(room); items [room, 1]; glass 2; alarm 3; wind 4."""
        rng = np.random.default_rng([room, 4])
        self.first = DIRECTIONS[int(rng.integers(4))]
        others = [d for d in DIRECTIONS if d != self.first]
        self.then = others[int(rng.integers(3))]
        self.turn_at = int(rng.integers(self.rules.earliest, self.rules.latest + 1))
        self.rng, self.embers = rng, 0  # the same stream then draws the embers

    def turned(self, tick: int) -> bool:
        return self.rules.turns and tick >= self.turn_at

    def direction(self, tick: int) -> str:
        return self.then if self.turned(tick) else self.first

    def factors(self, tick: int) -> tuple[float, float, float, float]:
        """Multipliers of p for fire moving east, west, north, south (FireGrid.step's order)."""
        s, d, side = self.rules.strength, self.direction(tick), self.rules.sideways
        return tuple(s if x == d else 1.0 / s if x == OPPOSITE[d] else side for x in DIRECTIONS)

    def throw_embers(self, state: np.ndarray, tick: int, wet: np.ndarray | None = None) -> list:
        """One tick of embers on the fire grid's `state` (changed in place): each cell burning now lights the cell
        `jump` downwind with chance `ember`, if that cell is plain floor (and dry). Returns the cells lit."""
        from fastenough.tasks.fire.fire import BURNING, NORMAL  # pylint: disable=import-outside-toplevel

        if self.rules.ember <= 0.0:
            return []
        (di, dj), n = VECTORS[self.direction(tick)], self.rules.jump
        burning = np.argwhere(state == BURNING)
        draws = self.rng.random(len(burning))
        lit = []
        for (i, j), u in zip(burning, draws):
            t = (int(i) + di * n, int(j) + dj * n)
            if u < self.rules.ember and 0 <= t[0] < state.shape[0] and 0 <= t[1] < state.shape[1] and state[t] == NORMAL \
                    and (wet is None or not wet[t]):
                lit.append(t)
        for t in lit:
            state[t] = BURNING
        self.embers += len(lit)
        return lit

    def seen(self, tick: int) -> dict:
        """What an agent may know: the wind now, and the rules; when it turns and where to only after it has."""
        r, d = self.rules, self.direction(tick)
        return {"direction": d, "vector": list(VECTORS[d]), "strength": r.strength, "turned": self.turned(tick),
                "turned_at": self.turn_at if self.turned(tick) else None, "turns": r.turns,
                "earliest": r.earliest, "latest": r.latest, "sideways": r.sideways, "ember": r.ember, "jump": r.jump}
