"""A program or instructions? (TASKS.md section 14, Dec 18).

The same writer and material as compile.py (the planner's games on rooms 100-109, two rounds, validation on
110-119), but the writer returns a short playbook in plain English instead of a program. A live model then plays with
the playbook added to its instructions (model_agents.model_every_command, run_rooms.py --playbook). This is the
setting of the closest prior work (a slow teacher writes instructions for a fast student, arXiv 2610.20665).

Here: the writer's system text and prompt, reading the playbook out of the reply and checking it, and turning a
run_rooms folder of validation rooms into the validation file round 2 is shown.

    python -m fastenough.research.fire.playbook --rows <run folder> --out <validation_roundN.json>
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

MAX_WORDS = 400       # asked for
ACCEPT_WORDS = 600    # a reply longer than this is not accepted (the reader pays for every word on every call)
MIN_WORDS = 20

SYSTEM = ("You write short playbooks for a language model that controls a rescue robot in a simulated room with a "
          "spreading fire. At every decision that model is shown the room as text and a menu of commands, and it answers "
          "with one option; your playbook is added to its instructions on every call. You get the text the model sees, "
          "recorded games of a planner (what it saw, what it chose, what happened), and sometimes the previous playbook "
          "with its scores. The planner tried each command in several imagined futures of the room and chose the best "
          "mean outcome; it is far too slow to run during play, so the playbook should capture what it does. Write "
          f"rules the model can apply at a glance. Return the playbook in ONE ```text block of at most {MAX_WORDS} words. "
          "Before it, write at most ten lines on what the recorded games show.")


def build_prompt(games_text: str, full_text: str, previous: str | None = None, validation: dict | None = None,
                 task: str = "fire") -> str:
    parts = ["# One complete text as the playing model sees it (layout, state lines, menu)\n\n" + full_text,
             "# Recorded games of the planner on training rooms (what it saw, what it chose, what happened)\n\n" + games_text]
    if previous:
        parts.append("# The previous round's playbook\n\n```text\n" + previous.rstrip() + "\n```")
    if validation:
        parts.append("# How the model scored with the previous playbook in each validation room\n\n"
                     + json.dumps(validation, indent=1))
    if task != "fire":
        parts.append(f"# The task\n\nThe model will play the {task} task; its text says what the task adds.")
    parts.append(f"# Task\n\nWrite the next playbook, at most {MAX_WORDS} words. Keep what worked and fix what the recorded "
                 "outcomes show going wrong (value lost to fire, a bag lost because the way home closed or the episode "
                 "ended, health lost, time spent standing or walking for little). Return it in one ```text block.")
    return "\n\n".join(parts)


def extract(text: str) -> str:
    """The last ```text ... ``` block of a reply (any fence if none is tagged text), else the whole reply."""
    blocks = re.findall(r"```text\s*\n(.*?)```", text, flags=re.S) or re.findall(r"```[a-z]*\s*\n(.*?)```", text, flags=re.S)
    return (blocks[-1] if blocks else text).strip() + "\n"


def audit(playbook: str) -> list:
    words = len(playbook.split())
    problems = []
    if words < MIN_WORDS:
        problems.append(f"too short: {words} words")
    if words > ACCEPT_WORDS:
        problems.append(f"too long: {words} words (limit {ACCEPT_WORDS})")
    return problems


def summarise_rows(folder, agent: str = "model") -> dict:
    """A run_rooms folder of validation rooms as the writer is shown it: score and death per room, and the mean."""
    rows = [r for p in sorted(Path(folder).glob("rows_*.csv")) for r in csv.DictReader(p.open(newline="")) if r["agent"] == agent]
    if not rows:
        raise SystemExit(f"no rows for agent {agent} in {folder}")
    rooms = {r["room"]: {"score": float(r["sim"]), "died": float(r["health"]) <= 0, "commands": int(r["commands"]),
                         "ticks": int(r["sim_ticks"])} for r in rows}
    scores = [v["score"] for v in rooms.values()]
    return {"rooms": dict(sorted(rooms.items(), key=lambda kv: int(kv[0]))), "n": len(scores),
            "mean": round(sum(scores) / len(scores), 4), "deaths": sum(v["died"] for v in rooms.values())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True, help="run_rooms folder of the validation rooms")
    ap.add_argument("--out", required=True)
    ap.add_argument("--agent", default="model")
    args = ap.parse_args(argv)
    record = summarise_rows(args.rows, args.agent)
    Path(args.out).write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in record.items() if k != "rooms"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
