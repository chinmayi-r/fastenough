"""Experiment 1 (TASKS.md section 11): Opus's score against the time charged per call (and, as a star, on the real clock), beside the compiled program and
the fair oracle on the same rooms. Reads the stored runs, plays nothing.

Run:  python fastenough/research/fire/scripts/thinking_time_plot.py   (writes results/tasks/plots/thinking_time.png and .csv)
"""
import csv
import glob
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

R = Path(__file__).resolve().parents[1] / "results"
TASKS = {"fire": 50, "alarm": 50, "glass": 50, "combo": 50, "burst": 50, "lockdown": 50}
INK, MUTED, OPUS, PROG, FAIR = "#0b0b0b", "#52514e", "#2a78d6", "#eb6834", "#1baf7a"


def opus(task):
    out = {}
    for f in glob.glob(str(R / f"firelab_sim/think_{task}_*s/rows_*.csv")):
        s = float(Path(f).parent.name.rsplit("_", 1)[1][:-1])
        for r in csv.DictReader(open(f)):
            if r["agent"] == "model":
                out.setdefault(s, {})[int(r["room"])] = float(r["sim"])
    return out


def per_room(pattern, key="score"):
    out = {}
    for f in glob.glob(str(R / pattern)):
        if f.endswith(".json"):
            out.update({int(k): v["score"] for k, v in json.load(open(f))["rooms"].items()})
        else:
            out.update({int(r["room"]): float(r[key]) for r in csv.DictReader(open(f))})
    return out


def main():
    fig, axes = plt.subplots(1, 6, figsize=(20, 3.8), sharey=True)
    rows = []
    for ax, (task, n) in zip(axes, TASKS.items()):
        o = opus(task)
        prog = per_room(f"tasks/compiled_planner/{task}/rooms_*.json")
        fair = per_room(f"tasks/oracle_fair/{task}_*.csv")
        times = sorted(o)
        ys = []
        for s in times:
            rooms = sorted(o[s])
            ys.append(sum(o[s].values()) / len(rooms))
            rows.append({"task": task, "seconds": s, "rooms": len(rooms), "opus": round(ys[-1], 4),
                         "program_same_rooms": round(sum(prog[k] for k in rooms) / len(rooms), 4),
                         "fair_oracle_same_rooms": round(sum(fair[k] for k in rooms) / len(rooms), 4)})
        xs = [max(s, 0.25) for s in times]  # 0 s drawn at 0.25 on the log axis
        ax.plot(xs, ys, color=OPUS, lw=2, marker="o", ms=5, label="Opus, live (time charged)")
        real = [r for f in glob.glob(str(R / f"firelab_sim/real_{task}/rows_*.csv")) for r in csv.DictReader(open(f))
                if r["agent"] == "model"]
        if real:  # Opus on the real clock: placed at its median measured seconds per call
            per_call = sorted(float(r["think_s"]) / max(1.0, float(r["thoughts"])) for r in real)
            x, y = per_call[len(per_call) // 2], sum(float(r["sim"]) for r in real) / len(real)
            ax.plot([x], [y], color=OPUS, marker="*", ms=14, ls="none", markeredgecolor="white",
                    label="Opus, real clock (its median s/call)")
            rows.append({"task": task, "seconds": f"real {x:.2f}", "rooms": len(real), "opus": round(y, 4),
                         "program_same_rooms": "", "fair_oracle_same_rooms": ""})
        p = sum(prog[k] for k in range(n)) / n
        f = sum(fair[k] for k in range(n)) / n
        ax.axhline(p, color=PROG, lw=2, ls="--", label="compiled program (~1 ms)")
        ax.axhline(f, color=FAIR, lw=2, ls=":", label="fair oracle (no clock)")
        ax.set_xscale("log")
        ax.set_xticks([0.25, 0.5, 1.5, 3, 5, 10, 30], ["0", "0.5", "1.5", "3", "5", "10", "30"])
        ax.minorticks_off()
        ax.set_title(f"{task} (rooms 0-{n - 1})", color=INK, fontsize=11)
        ax.set_xlabel("seconds charged per call", color=MUTED)
        ax.grid(axis="y", color="#e6e5e0", lw=0.8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(colors=MUTED)
    axes[0].set_ylabel("score", color=MUTED)
    axes[0].set_ylim(0, 1)
    axes[0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.tight_layout()
    out = R / "tasks/plots"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "thinking_time.png", dpi=140)
    with open(out / "thinking_time.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
