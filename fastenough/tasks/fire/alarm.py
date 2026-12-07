"""The alarm task: a deadline the robot does not know at the start. No simulator behind it.

Like firelab/fire.py and firelab/items.py this file knows only ticks; firelab/env.py asks it once per tick.
  - Each room draws a hidden deadline tick, uniform in [earliest, latest]. The range is part of the rules,
    so an agent knows it; the draw is not shown.
  - `warning` ticks before the deadline the alarm goes off (a sound, or a flashing light: `signal`). From then
    on the agent sees it, and so knows the deadline exactly.
  - At the deadline, `effect` happens:
      "door": the doorway in the partition closes. The robot can no longer cross between the two halves of
               the room; a robot on the far side cannot reach the safe strip, so its bag is as good as lost.
      "end":   the episode ends there, as if half the floor were burning; the bag is lost.
The fire keeps spreading as in the fire task; a closed door does not stop it (the fire never depends on the
robot or the door, which is what the planners rely on).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EFFECTS = ("door", "end")
NEVER = 10 ** 6  # the deadline of a room with no alarm
SIGNALS = ("sound", "light")


@dataclass(frozen=True)
class AlarmRules:
    """The settings. Defaults put the deadline inside the usual length of a fire-task run (about 320 ticks)."""

    earliest: int = 100  # the deadline is drawn uniformly from these ticks, both included
    latest: int = 300
    warning: int = 30  # the alarm goes off this many ticks before the deadline (3 s: about 6 cells of walking)
    effect: str = "door"
    signal: str = "sound"  # only a label for now: the grid task has no sound or image, the agent is told either way
    hidden: bool = False  # the lockdown task: the robot is not told an alarm may come until it sounds
    chance: float = 1.0  # the share of rooms that have an alarm at all (the others never sound)

    def __post_init__(self) -> None:
        assert 0 <= self.earliest <= self.latest, "need 0 <= earliest <= latest"
        assert self.warning >= 0 and self.effect in EFFECTS and self.signal in SIGNALS and 0.0 <= self.chance <= 1.0


class Alarm:
    """One room's alarm: the hidden deadline and what the robot has heard so far."""

    def __init__(self, rules: AlarmRules = AlarmRules()) -> None:
        self.rules = rules
        self.deadline = rules.latest

    def place(self, room: int) -> None:
        """Draw the deadline from the alarm's own stream, so the fire and the items of room `room` stay the same."""
        rng = np.random.default_rng([room, 3])  # fire: default_rng(room); items: [room, 1]; glass: [room, 2]
        self.deadline = int(rng.integers(self.rules.earliest, self.rules.latest + 1))
        if self.rules.chance < 1.0 and np.random.default_rng([room, 7]).random() >= self.rules.chance:
            self.deadline = NEVER  # this room has no alarm (its own stream, so the deadline draw above is unchanged)

    @property
    def sounds_at(self) -> int:
        """The tick the alarm goes off."""
        return max(0, self.deadline - self.rules.warning)

    def on(self, tick: int) -> bool:
        return tick >= self.sounds_at

    def passed(self, tick: int) -> bool:
        """The deadline has come: the door is shut (or the episode is over)."""
        return tick >= self.deadline

    def seen(self, tick: int) -> dict:
        """What an agent may know at `tick`: the rules always, the deadline only once the alarm is on."""
        r, on = self.rules, self.on(tick)
        return {
            "on": on, "since": self.sounds_at if on else None, "deadline": self.deadline if on else None,
            "ticks_to_deadline": max(0, self.deadline - tick) if on else None,
            "passed": self.passed(tick), "door_open": not (r.effect == "door" and self.passed(tick)),
            "earliest": r.earliest, "latest": r.latest, "warning": r.warning, "effect": r.effect, "signal": r.signal,
        }
