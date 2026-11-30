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

from fastenough.tasks.fire.items import BAG, FLOOR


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


def chain(eps: np.ndarray, rules: ClockRules, after=None) -> np.ndarray:
    """x for every stage, from the draws `eps`. The last axis runs over stages; other axes are separate clocks.
    `after`: the x of the stage just before the first one drawn here. Without it the chain starts afresh."""
    xmax, step = math.log(rules.limit), rules.sigma * math.sqrt(1 - rules.rho**2)
    x = np.empty(eps.shape)
    first = rules.sigma * eps[..., 0] if after is None else rules.rho * (after - rules.shift) + step * eps[..., 0]
    x[..., 0] = np.clip(rules.shift + first, -xmax, xmax)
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

    def redraw(self, tick: float, eps) -> None:
        """Another future (chunk 12d, for the fair oracle): every stage after the one running at `tick` gets a new
        slowness from the draws `eps`, carried on from the present one. The past and the present stage stay, and so
        does everything an agent is shown at `tick`."""
        j = self.stage(tick)
        if j + 1 < len(self.work):
            self.x[j + 1:] = chain(np.asarray(eps, dtype=float)[: len(self.work) - j - 1], self.rules, after=self.x[j])
            self.end = np.cumsum(self.work * np.exp(self.x))
            self._fits.clear()


# Part 2 (chunk 12b): the kinds of item, and every item of one room. Still no simulator behind it.

RISE, HOLD, FALL = "rise", "hold", "fall"  # how the value moves through a phase: v f^2, then v, then v (1 - f)


@dataclass(frozen=True)
class Kind:
    """One kind of item: its phases as (name, nominal ticks, shape), and what stops its clock."""

    phases: tuple = ()
    stops: str = "pick"  # "pick": the clock stops once the item is in the bag; "bank": it runs on in the bag

    @property
    def lengths(self) -> tuple:
        return tuple(ticks for _, ticks, _ in self.phases)


KINDS = {
    "bake": Kind((("rise", 120, RISE), ("hold", 40, HOLD), ("burn", 20, FALL)), "pick"),
    "ferment": Kind((("rise", 140, RISE), ("hold", 80, HOLD), ("sour", 80, FALL)), "bank"),
    "keep": Kind((("hold", 150, HOLD), ("spoil", 60, FALL)), "bank"),  # good for a while, then it goes bad (A106 b)
    "plain": Kind(),  # an errand: worth its value whenever it is fetched
}


@dataclass(frozen=True)
class TimedRules:
    """The settings of the timed task (PLAN.md 12.1, A106). Items the mix does not name are plain."""

    clock: ClockRules = ClockRules()
    mix: tuple = (("bake", 3), ("ferment", 2))
    draws: int = 256  # normal draws kept per item; the longest kind, ferment, uses 134
    exact: bool = False  # the twin of a room (checklist item 12): the same clocks, but the exact times are shown


def cells_away(start, open_cells, cells, reach: int = 1) -> list:
    """Cells the robot walks from `start`, over `open_cells`, until each of `cells` is in reach. None: it cannot.
    The same four moves and the same reach as fastenough.tasks.fire.skills.Skills.route and Skills.near."""
    steps, layer = {tuple(start): 0}, [tuple(start)]
    while layer:
        nxt = []
        for i, j in layer:
            for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if n in open_cells and n not in steps:
                    steps[n] = steps[i, j] + 1
                    nxt.append(n)
        layer = nxt
    return [min((d for (a, b), d in steps.items() if abs(a - i) <= reach and abs(b - j) <= reach), default=None)
            for i, j in cells]


class Timed:
    """The kind and the clock of every item in one room. The room asks it once per tick what each item is worth."""

    def __init__(self, rules: TimedRules = TimedRules()) -> None:
        self.rules = rules
        self.kinds: list[str] = []
        self.clocks: list[Clock | None] = []  # None for a plain item
        self.swapped = self.unfit = 0  # timed kinds moved to a nearer item when dealt; and those left too far away

    def fits(self, kind: str, away: int | None, walk: int = 4, pick: int = 10, drop: int = 5) -> bool:
        """Can an item of `kind`, `away` cells from the start, be collected before it is worth nothing, even on its
        fastest clock? A kind whose clock runs on in the bag must be carried back and banked by then as well."""
        k = KINDS[kind]
        if not k.phases or away is None:
            return not k.phases
        trip = walk * away + pick + (walk * away + drop if k.stops == "bank" else 0)
        return trip <= sum(k.lengths) / self.rules.clock.limit

    def place(self, room: int, away: list, **costs) -> None:
        """Deal the kinds to the items and draw every clock, from the task's own stream. `away`: cells from the robot's
        start to each item (cells_away). A timed kind dealt to an item too far away for it swaps with the first plain
        item that is near enough."""
        rng, n = np.random.default_rng([room, 8]), len(away)  # fire: room; items 1; glass 2; ... extinguisher 7
        deal = [kind for kind, count in self.rules.mix for _ in range(count)]
        assert len(deal) <= n, "the mix names more items than the room has"
        kinds = ["plain"] * n
        for kind, k in zip(deal, rng.permutation(n)):
            kinds[int(k)] = kind
        eps = rng.normal(size=(n, self.rules.draws))  # every draw of every clock: row k is item k's, whatever its kind
        self.swapped = 0
        for k in range(n):
            if not self.fits(kinds[k], away[k], **costs):
                near = [q for q in range(n) if kinds[q] == "plain" and self.fits(kinds[k], away[q], **costs)]
                if near:
                    kinds[k], kinds[near[0]], self.swapped = "plain", kinds[k], self.swapped + 1
        self.kinds = kinds
        self.unfit = sum(not self.fits(kind, away[k], **costs) for k, kind in enumerate(kinds))
        self.clocks = [Clock(self.rules.clock, KINDS[kind].lengths, eps[k]) if KINDS[kind].phases else None
                       for k, kind in enumerate(kinds)]

    def value(self, k: int, tick: float, start: float) -> float:
        """What item k, worth `start` at its best, is worth if its clock stops at `tick`."""
        clock, phases = self.clocks[k], KINDS[self.kinds[k]].phases
        if clock is None:
            return start
        p = clock.phase(tick)
        if p == len(phases):
            return 0.0
        f, shape = clock.done(tick), phases[p][2]
        return start * (f * f if shape == RISE else 1.0 if shape == HOLD else 1.0 - f)

    def runs(self, k: int, where: int) -> bool:
        """Does item k's clock run while the item is at `where` (floor, bag, saved or lost)?"""
        return self.clocks[k] is not None and (where == FLOOR or (where == BAG and KINDS[self.kinds[k]].stops == "bank"))

    def tick(self, tick: int, items) -> None:
        """Write what each item is worth at `tick` into the room's items, for the items whose clock still runs."""
        for k in range(len(self.kinds)):
            if self.runs(k, items.where[k]):
                items.value[k] = self.value(k, tick, items.start[k])

    # Chunk 12c: what an agent is told. Only the present stage is used, never a later draw (checklist item 8).

    def rising(self, k: int, tick: float) -> bool:
        """Is item k in a phase where waiting makes it worth more?"""
        clock, phases = self.clocks[k], KINDS[self.kinds[k]].phases
        return clock is not None and clock.phase(tick) < len(phases) and phases[clock.phase(tick)][2] == RISE

    def seen(self, k: int, tick: int, where: int) -> dict:
        """Item k's clock as an agent sees it at `tick`: the present phase, the share of it done, and for the end of
        every phase still to come a range of whole ticks from now, with the hard limits. With rules.exact (the twin)
        the range is the one true number: the phase is over that many ticks from now, and not one tick sooner."""
        kind, clock = self.kinds[k], self.clocks[k]
        phases = KINDS[kind].phases
        if not self.runs(k, where) or clock.phase(tick) == len(phases):  # plain, stopped, or worth nothing by now
            return {"kind": kind, "running": False, "phase": None, "done": None, "rising": False, "ends": []}
        p, ends = clock.phase(tick), []
        for q in range(p, len(phases)):
            (low, high), (least, most) = clock.shown(tick, q), clock.limits(tick, q)
            if self.rules.exact:
                low = high = math.ceil(clock.ends(q)) - tick
            ends.append({"phase": phases[q][0], "ticks": [math.floor(low), math.ceil(high)],
                         "limits": [math.floor(least), math.ceil(most)]})
        return {"kind": kind, "running": True, "phase": phases[p][0], "done": round(clock.done(tick), 2),
                "rising": phases[p][2] == RISE, "ends": ends}

    def redraw(self, tick: int, where: list, seed) -> None:
        """Another future for every clock that still runs, from the stream `seed`. Row k of the draws is item k's."""
        eps = np.random.default_rng(seed).normal(size=(len(self.kinds), self.rules.draws))
        for k, clock in enumerate(self.clocks):
            if self.runs(k, where[k]):
                clock.redraw(tick, eps[k])

    def rules_seen(self) -> dict:
        """The rules an agent is told: each kind in the room with its phases as [name, ticks at nominal speed, how the
        value moves], what stops its clock, the share of the time a range holds the truth, and the limit factor."""
        c = self.rules.clock
        return {"kinds": {kind: {"phases": [list(phase) for phase in KINDS[kind].phases], "clock_stops": KINDS[kind].stops}
                          for kind in sorted(set(self.kinds))},
                "range_holds_truth": c.cover, "limit": c.limit, "exact": self.rules.exact}
