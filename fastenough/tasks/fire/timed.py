"""The timed task, part 1 (chunk 12a): the clock of one item. No simulator and no room behind it.

An item goes through phases (a bake item: rise, hold, burn). A phase has W ticks of work at nominal speed. How slow
the item runs is redrawn each time a share 1 - gamma of the work left is done; that stretch is a stage. x, the log
of the slowness, is a chain with memory:
    x_n = clip(shift + rho (x_{n-1} - shift) + sigma sqrt(1 - rho^2) eps_n, -xmax, +xmax),    eps_n ~ N(0, 1)
and stage n lasts (its work) * exp(x_n) ticks. Every eps is drawn before the episode starts, so every end time is
fixed then: nothing is drawn during the run, and nothing depends on the robot (llm_notes/TIMED_ITEMS_SPEC.md,
sections 2 and 3).

An agent is never shown an end time. It is shown a range for the ticks left: the rest of the present stage, which
is known, plus a log-normal fit to the sum of the later stages given the present slowness. The truth is inside the
range a share `cover` of the looks. `z` and `shift` are set by fastenough/design/clock_math.py so that this is true
and so that the median phase takes its nominal time. The hard limits, work left / limit and work left * limit, are
never broken.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ClockRules:
    """The settings of every clock (A105, A107). z and shift are calculated, not chosen: clock_math.calibrate."""

    gamma: float = 0.9  # a stage is the next 1 - gamma of the work left in the phase
    memory: float = math.log(2)  # how far the slowness is remembered, in the log of the work left: one halving
    sigma: float = 0.55  # spread of the log slowness
    limit: float = 2.8  # hard limit: no stage runs more than this many times slower or faster than nominal
    cover: float = 0.8  # the share of looks at which the truth is inside the shown range
    z: float = 1.1362  # half-width of the shown range in fitted standard deviations; calculated for cover 0.8
    shift: float = -0.0796  # centre of x; calculated so that the median phase lasts its nominal time

    @property
    def rho(self) -> float:
        """Correlation of x between one stage and the next."""
        return self.gamma ** (1 / self.memory)


def stages(lengths, gamma: float) -> tuple[np.ndarray, np.ndarray]:
    """The work of every stage of every phase, in order, and the phase each stage belongs to."""
    work, phase = [], []
    for p, length in enumerate(lengths):
        count = math.ceil(math.log(length) / -math.log(gamma))  # stages until less than one tick of work is left
        work += list(length * (1 - gamma) * gamma ** np.arange(count)) + [length * gamma**count]  # the crumb is a stage too
        phase += [p] * (count + 1)
    return np.array(work), np.array(phase)


def chain(eps: np.ndarray, rules: ClockRules) -> np.ndarray:
    """x for every stage, from the draws `eps`. The last axis runs over stages; other axes are separate clocks."""
    xmax, step = math.log(rules.limit), rules.sigma * math.sqrt(1 - rules.rho**2)
    x = np.empty(eps.shape)
    x[..., 0] = np.clip(rules.shift + rules.sigma * eps[..., 0], -xmax, xmax)
    for n in range(1, eps.shape[-1]):
        x[..., n] = np.clip(rules.shift + rules.rho * (x[..., n - 1] - rules.shift) + step * eps[..., n], -xmax, xmax)
    return x


def fit(xj, weights: np.ndarray, rules: ClockRules) -> tuple:
    """Log-normal fit (Fenton-Wilkinson) to sum_m weights[m] * exp(x_{j+1+m}) given x_j. Returns the mean and the
    standard deviation of its log. The clip is not in the formula; z is set with the clip in (clock_math.py)."""
    m = np.arange(1, len(weights) + 1)
    r, var = rules.rho, rules.sigma**2
    mean_x = rules.shift + np.multiply.outer(np.asarray(xj, dtype=float) - rules.shift, r**m)  # E[x_{j+m} | x_j]
    each = np.exp(mean_x + var * (1 - r ** (2 * m)) / 2)  # E[exp(x_{j+m}) | x_j]
    cov = var * (r ** np.abs(m[:, None] - m[None, :]) - r ** (m[:, None] + m[None, :]))
    parts = each * weights  # the mean of every later stage's time
    mean = parts.sum(axis=-1)
    spread = ((parts @ (np.exp(cov) - 1)) * parts).sum(axis=-1)  # the variance of their sum
    s2 = np.log1p(spread / mean**2)
    return np.log(mean) - s2 / 2, np.sqrt(s2)


class Clock:
    """One item's phases on one chain. Built before the episode; after that it only answers questions about a tick."""

    def __init__(self, rules: ClockRules, lengths, eps) -> None:
        self.rules, self.lengths = rules, tuple(lengths)
        self.work, self.phase_of = stages(self.lengths, rules.gamma)
        self.x = chain(np.asarray(eps, dtype=float)[: len(self.work)], rules)
        self.end = np.cumsum(self.work * np.exp(self.x))  # the tick each stage ends: fixed from here on
        self.last = [int(np.flatnonzero(self.phase_of == p)[-1]) for p in range(len(self.lengths))]  # last stage of phase p
        self._fits: dict = {}  # (stage, phase) -> the two factors of the shown range, worked out once

    def stage(self, tick: float) -> int:
        """The stage running at `tick`; len(self.work) once every phase is over."""
        return int(np.searchsorted(self.end, tick, side="right"))

    def phase(self, tick: float) -> int:
        """The phase running at `tick`; len(self.lengths) once every phase is over."""
        j = self.stage(tick)
        return int(self.phase_of[j]) if j < len(self.work) else len(self.lengths)

    def ends(self, p: int) -> float:
        """The tick phase p ends. The truth: for the room, the oracle and the tests, never for an agent."""
        return float(self.end[self.last[p]])

    def work_left(self, tick: float, p: int | None = None) -> float:
        """Ticks of work at nominal speed from `tick` to the end of phase p (default: the present phase)."""
        j = self.stage(tick)
        if j >= len(self.work) or (p is not None and p < self.phase_of[j]):
            return 0.0
        p = int(self.phase_of[j]) if p is None else p
        return float((self.end[j] - tick) * math.exp(-self.x[j]) + self.work[j + 1 : self.last[p] + 1].sum())

    def done(self, tick: float) -> float:
        """The share of the present phase that is done, from 0 to 1."""
        p = self.phase(tick)
        return 1.0 if p == len(self.lengths) else 1.0 - self.work_left(tick) / self.lengths[p]

    def limits(self, tick: float, p: int | None = None) -> tuple[float, float]:
        """The least and the most ticks from `tick` to the end of phase p that any draw could give."""
        left = self.work_left(tick, p)
        return left / self.rules.limit, left * self.rules.limit

    def shown(self, tick: float, p: int | None = None) -> tuple[float, float]:
        """The range an agent sees for the ticks from `tick` to the end of phase p (default: the present phase)."""
        j = self.stage(tick)
        if j >= len(self.work) or (p is not None and p < self.phase_of[j]):
            return 0.0, 0.0
        p = int(self.phase_of[j]) if p is None else p
        known, later = float(self.end[j] - tick), self.work[j + 1 : self.last[p] + 1]
        if len(later) == 0:
            return known, known  # the last stage of the phase: its speed is already seen
        if (j, p) not in self._fits:
            mu, s = fit(self.x[j], later, self.rules)
            self._fits[j, p] = math.exp(mu - self.rules.z * s), math.exp(mu + self.rules.z * s)
        low, high = self._fits[j, p]
        least, most = self.limits(tick, p)
        return max(known + low, least), min(known + high, most)
