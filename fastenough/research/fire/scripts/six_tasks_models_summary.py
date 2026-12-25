"""Jev and the first-option control on the six tasks alarm, glass, wind, flood, people and extinguisher, beside the
rows already stored for those tasks. Reads files only; plays nothing.

Per task, rooms 0 to 49: the reflex and the fair oracle from the stored rows, the two written programs, Jev before every
command and the control that always takes option A of the menu, with paired gaps and bootstrap 95 % intervals. For
the alarm and the glass also the stored Opus rows against the control on the rooms Opus played.
Run: python fastenough/research/fire/scripts/six_tasks_models_summary.py   (PYTHONPATH = repo root)
"""
import csv
import glob
import json
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval

R = Path(__file__).resolve().parents[1] / "results"
TASKS = ("alarm", "glass", "wind", "flood", "people", "extinguisher")


def sim(tag: str) -> dict:
    rows = [r for p in sorted(glob.glob(str(R / "firelab_sim" / tag / "rows_*.csv"))) for r in csv.DictReader(open(p, newline=""))]
    return {int(r["room"]): r for r in rows if r["agent"] == "model"}


def hers(pattern: str, agent: str | None = None) -> dict:
    rows = [r for p in sorted(glob.glob(str(R / "tasks" / pattern))) for r in csv.DictReader(open(p, newline=""))]
    return {int(r["room"]): float(r["score"]) for r in rows if (agent is None or r["agent"] == agent) and r.get("setting", "main") == "main" and int(r["room"]) < 50}


def program(folder: str, task: str) -> dict:
    path = R / "tasks" / folder / task / "rooms_0_49.json"
    return {int(k): v["score"] for k, v in json.load(open(path))["rooms"].items()} if path.exists() else {}


def gap(a: dict, b: dict) -> str:
    rooms = sorted(set(a) & set(b))
    if not rooms:
        return "none"
    d = np.array([a[k] - b[k] for k in rooms])
    lo, hi = paired_interval(d) if d.any() else (0.0, 0.0)
    return f"{d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]"


mean = lambda d: f"{np.mean(list(d.values())):.3f}" if d else "  -  "
for task in TASKS:
    jev_rows, first_rows = sim(f"six_jev_{task}"), sim(f"six_first_option_{task}")
    jev, first = {k: float(r["sim"]) for k, r in jev_rows.items()}, {k: float(r["sim"]) for k, r in first_rows.items()}
    reflex, fair = hers(f"all_tasks_rooms_0/{task}_0*.csv", "reflex"), hers(f"oracle_fair/{task}_*.csv")
    by_haiku = program("compiled_v2" if task in ("alarm", "glass") else "compiled_more", task)
    by_planner = program("compiled_planner", task)
    print(f"\n== {task}: reflex {mean(reflex)}  first option {mean(first)} (n={len(first)})  Jev {mean(jev)} (n={len(jev)})  "
          f"program from Haiku's games {mean(by_haiku)}  program from the planner's games {mean(by_planner)}  fair oracle {mean(fair)}")
    if jev_rows:
        calls = np.mean([float(r["thoughts"]) for r in jev_rows.values()])
        print(f"   Jev: {calls:.1f} calls a room, {sum(float(r['measured_s']) for r in jev_rows.values()) / max(1.0, calls * len(jev_rows)):.2f} s a call, "
              f"{sum(float(r['cost_usd']) for r in jev_rows.values()):.4f} dollars")
    print(f"   Jev - reflex {gap(jev, reflex)}   first option - reflex {gap(first, reflex)}   Jev - first option {gap(jev, first)}")
    print(f"   program from the planner's games - first option {gap(by_planner, first)}   fair oracle - first option {gap(fair, first)}")
    opus = {k: float(r["sim"]) for k, r in sim(f"tasks_opus_{task}").items()}
    if opus:
        rooms = sorted(opus)
        print(f"   the stored Opus rows, rooms {rooms[0]} to {rooms[-1]}: {mean(opus)}; on those rooms: reflex {mean({k: reflex[k] for k in rooms})}, "
              f"first option {mean({k: first[k] for k in rooms if k in first})}, Jev {mean({k: jev[k] for k in rooms if k in jev})}; "
              f"Opus - first option {gap(opus, first)}; Opus - Jev {gap(opus, jev)}")
