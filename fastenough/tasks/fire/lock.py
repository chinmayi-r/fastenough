"""The lock task (TASKS.md section 16, Dec 18): a door that opens only for a code worked out from the room.

Made to test what makes thinking on the spot pay: a surprise the preparation could anticipate, or a problem it never
saw. The doorway in the partition is shut from the start, so items beyond it cannot be banked until it opens. A keypad
stands next to the doorway on the robot's side. The code is one digit, given by a rule written in words that is
drawn per room from a pool of rule kinds. A program written in advance can carry out every kind it saw in training;
a kind it never saw it cannot read, while a language model can, at the price of thinking time.

  - The rule kinds are split into TRAIN and NOVEL. Training rooms (100-119) draw only TRAIN kinds. In a test room
    the kind is NOVEL with chance `novel_share` (the task's knob: lock 0, lock_n25 0.25, lock_n50 0.5, lock_n100 1).
  - Entering a digit, from the keypad's cell or one next to it, takes `entry_ticks`. A wrong digit costs
    `penalty_ticks` of standing (the keypad blocks) and one of `attempts`; with none left the door stays shut.
  - The keypad shows a number from 0 to 9, drawn per room; the code is the last digit of that number plus what the
    rule gives, so every digit is as likely and guessing opens the door in about one room in five.
  - The code is fixed at reset from what the robot sees then: the items' cells and values, the robot's cell, the
    cell where the fire started, and the partition's row. Nothing random is drawn later.
Like alarm.py this file knows only cells and ticks; env.py asks it once per tick.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

Cell = tuple


@dataclass(frozen=True)
class Facts:
    """What the code is computed from. items: (cell, value at reset) per item, in item order."""

    items: tuple
    robot: Cell
    fire: Cell
    door_row: int  # the partition's row; the far side is the rows below it (as the people task's "beyond the door")


def _far(f: Facts) -> list:
    return [(c, v) for c, v in f.items if c[1] < f.door_row]


def _near(f: Facts) -> list:
    return [(c, v) for c, v in f.items if c[1] > f.door_row]


def _steps(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# (name, the rule in words, the number it gives). The code is the number's last digit.
TRAIN = (
    ("count_above_2", "the number of items worth more than 2", lambda f: sum(v > 2 for _, v in f.items)),
    ("total_value", "the last digit of the total value of all items", lambda f: round(sum(v for _, v in f.items))),
    ("far_total", "the last digit of the total value of the items beyond the partition",
     lambda f: round(sum(v for _, v in _far(f)))),
    ("left_half", "the number of items in columns 0 to 7", lambda f: sum(c[0] <= 7 for c, _ in f.items)),
    ("fire_column", "the last digit of the column where the fire started", lambda f: f.fire[0]),
    ("count_low", "the number of items worth 1 or 2", lambda f: sum(v <= 2 for _, v in f.items)),
)
NOVEL = (
    ("nearest_fire", "the value of the item nearest to where the fire started, counting steps along rows and columns "
                     "(if several are equally near, the most valuable of them)",
     lambda f: round(max(f.items, key=lambda cv: (-_steps(cv[0], f.fire), cv[1]))[1])),
    ("columns_of_valuable", "the last digit of the sum of the columns of the items worth 5 or more",
     lambda f: sum(c[0] for c, v in f.items if v >= 5)),
    ("near_robot", "the number of items at most 4 steps from the robot's starting cell, counting steps along rows "
                   "and columns", lambda f: sum(_steps(c, f.robot) <= 4 for c, _ in f.items)),
    ("best_row_col", "the last digit of the row plus the column of the most valuable item (if several, the one in "
                     "the lowest column)", lambda f: sum(min((c for c, v in f.items if v == max(v2 for _, v2 in f.items)),
                                                             key=lambda c: (c[0], c[1])))),
    ("distinct_values", "the number of different values among the items", lambda f: len({round(v, 3) for _, v in f.items})),
    ("near_minus_far", "the last digit of the difference between the number of items on the robot's side of the "
                       "partition and the number beyond it (larger minus smaller)",
     lambda f: abs(len(_near(f)) - len(_far(f)))),
)
KINDS = TRAIN + NOVEL
TRAINING_ROOMS = range(100, 120)  # the planner's games (100-109) and validation (110-119): TRAIN kinds only


@dataclass(frozen=True)
class LockRules:
    novel_share: float = 0.0
    entry_ticks: int = 5
    penalty_ticks: int = 40  # 4 s of standing after a wrong digit
    attempts: int = 2
    digits: tuple = tuple(range(10))

    def __post_init__(self) -> None:
        assert 0.0 <= self.novel_share <= 1.0 and self.entry_ticks >= 1 and self.penalty_ticks >= 0 and self.attempts >= 1


@dataclass
class Lock:
    """One room's lock: the rule, the code, the keypad, attempts left, and the entry under way."""

    rules: LockRules = field(default_factory=LockRules)
    kind: int = 0  # index into KINDS
    code: int = 0
    shown: int = 0  # the number on the keypad
    keypad: Cell = (0, 0)
    locked: bool = True
    attempts: int = 2
    job: str | None = None  # "code" while a digit is being entered, "lockout" while the keypad blocks
    left: int = 0
    digit: int = -1  # the digit being entered

    def place(self, room: int, facts: Facts, keypad: Cell) -> None:
        """Draw the rule kind from the lock's own stream (fire, items and the other tasks' draws stay the same)."""
        rng = np.random.default_rng([room, 9])
        novel = room not in TRAINING_ROOMS and rng.random() < self.rules.novel_share
        pool = NOVEL if novel else TRAIN
        pick = int(rng.integers(len(pool)))
        self.kind = (len(TRAIN) if novel else 0) + pick
        self.shown = int(rng.integers(10))
        self.code = (self.shown + int(KINDS[self.kind][2](facts))) % 10
        self.keypad, self.locked, self.attempts = tuple(keypad), True, self.rules.attempts
        self.job, self.left, self.digit = None, 0, -1

    @property
    def rule(self) -> str:
        return KINDS[self.kind][1]

    @property
    def novel(self) -> bool:
        return self.kind >= len(TRAIN)

    def in_reach(self, here: Cell) -> bool:
        return max(abs(here[0] - self.keypad[0]), abs(here[1] - self.keypad[1])) <= 1

    def can_enter(self, here: Cell) -> bool:
        return self.locked and self.attempts > 0 and self.job is None and self.in_reach(here)

    def start(self, here: Cell, digit: int) -> bool:
        if not self.can_enter(here) or digit not in self.rules.digits:
            return False
        self.job, self.left, self.digit = "code", self.rules.entry_ticks, int(digit)
        return True

    def tick(self) -> bool:
        """One tick of the entry or the lockout. True on the tick the door opens."""
        if self.job is None:
            return False
        self.left -= 1
        if self.left > 0:
            return False
        if self.job == "code":
            if self.digit == self.code:
                self.locked, self.job, self.digit = False, None, -1
                return True
            self.attempts -= 1
            self.digit = -1
            if self.rules.penalty_ticks > 0:
                self.job, self.left = "lockout", self.rules.penalty_ticks
                return False
        self.job, self.left = None, 0
        return False

    def seen(self) -> dict:
        """What an agent may know: the rule in words and the keypad, never the code or whether the rule is new."""
        r = self.rules
        return {"locked": self.locked, "keypad": list(self.keypad), "shown": self.shown, "rule": self.rule, "attempts_left": self.attempts,
                "entry_ticks": r.entry_ticks, "penalty_ticks": r.penalty_ticks, "digits": list(r.digits),
                "busy": self.job, "busy_left": self.left}
