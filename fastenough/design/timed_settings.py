"""The timed task's settings, tried on the grid version: one row per setting, the same rooms and the same agents.

The alarm, glass, wind, flood, people and extinguisher tasks have a table of every setting tried (research/fire/TASKS.md
sections 4 and 6); the fire task's rules were searched the same way (design/gate_grid.py). This is that table for the
timed task. Nothing in the task changes: the settings here are tried on the board only, and choosing one is the
owner's call.

A setting may change: sigma (how far a clock runs from its nominal speed; z and shift are calculated again for it by
clock_math.calibrate), the lengths of a kind's phases, and the mix of kinds. Every clock keeps its own random draws
from one setting to the next, so the rows differ by the setting and not by luck.

Run:  python -m fastenough.design.timed_settings              (rooms 0 to 49, about 15 minutes with 3 workers)
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import io
from multiprocessing import Pool

import numpy as np

from fastenough.design import timed_grid
from fastenough.design.clock_math import calibrate
from fastenough.tasks.fire import timed
from fastenough.tasks.fire.gate import paired_interval

NOW = {kind: timed.KINDS[kind] for kind in timed.KINDS}  # the kinds as the task has them
SETTINGS = {
    "as the task is now": {},
    "calmer clocks, sigma 0.25": {"sigma": 0.25},
    "wilder clocks, sigma 0.85": {"sigma": 0.85},
    "short holds: bake 20, ferment 40": {"bake": (120, 20, 20), "ferment": (140, 40, 80)},
    "long holds: bake 80, ferment 160": {"bake": (120, 80, 20), "ferment": (140, 160, 80)},
    "fast rise: bake 60, ferment 70": {"bake": (60, 40, 20), "ferment": (70, 80, 80)},
    "slow rise: bake 200, ferment 240": {"bake": (200, 40, 20), "ferment": (240, 80, 80)},
    "fewer timed items: 2 bake, 1 ferment": {"mix": (("bake", 2), ("ferment", 1))},
    "more timed items: 4 bake, 3 ferment": {"mix": (("bake", 4), ("ferment", 3))},
}
RUNS = (("reflex", 0), ("planner_shown", 0), ("planner_known", 0), ("planner_shown_once", 0), ("planner_shown", 20))


def use(setting: dict) -> timed.TimedRules:
    """Put a setting in force in this process and return its rules. Lengths are written into timed.KINDS, which the
    board reads; a kind the setting does not name goes back to what the task has."""
    for kind, was in NOW.items():
        ticks = setting.get(kind)
        phases = was.phases if ticks is None else tuple((name, n, shape) for (name, _, shape), n in zip(was.phases, ticks))
        timed.KINDS[kind] = dataclasses.replace(was, phases=phases)
    clock = dataclasses.replace(timed.ClockRules(), **{k: setting[k] for k in ("sigma", "z", "shift") if k in setting})
    return timed.TimedRules(clock=clock, mix=setting.get("mix", timed.TimedRules().mix))


def one(job: tuple) -> float:
    """The score of one agent in one room under one setting."""
    room, setting, name, charge = job
    choose = timed_grid.AGENTS[name]
    return timed_grid.play(*timed_grid.load(room, use(setting)), choose() if isinstance(choose, type) else choose, charge)[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only", nargs="+", default=list(SETTINGS), help="the settings to try, by name")
    args = ap.parse_args(argv)
    rooms = range(args.first, args.first + args.rooms)
    print("mean score over the rooms; gap = planner on what is shown minus the reflex, 95 % interval; 'not knowing' = exact times minus shown")
    print(f"{'setting':38s} reflex  shown  exact   once  shown,2s   gap                     not knowing  full marks, exact")
    with Pool(args.workers) as pool:
        for label in args.only:
            setting = dict(SETTINGS[label])
            if "sigma" in setting:  # the shown range is made to hold the truth 80 % of the time at this sigma too
                with contextlib.redirect_stdout(io.StringIO()):
                    setting["shift"], setting["z"] = calibrate(rules=dataclasses.replace(timed.ClockRules(), sigma=setting["sigma"]))
            got = [np.array(pool.map(one, [(room, setting, name, charge) for room in rooms])) for name, charge in RUNS]
            reflex, shown, exact, once, slow = got
            lo, hi = paired_interval(shown - reflex)
            print(f"{label:38s} {reflex.mean():.3f}  {shown.mean():.3f}  {exact.mean():.3f}  {once.mean():.3f}  {slow.mean():.3f}     "
                  f"{(shown - reflex).mean():+.3f} [{lo:+.3f}, {hi:+.3f}]  {(exact - shown).mean():+.3f}       {int((exact > 0.999).sum())}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
