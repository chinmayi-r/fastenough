"""The planner as a critic of a program (TASKS.md section 11, experiments 4 and 5).

A program plays a room. Before each of its commands, the fair oracle (oracle.py, K redrawn futures, no knowledge of
the future) scores the program's command and every other command on the menu, from the very state the program is in.
Where the planner would have chosen differently, and by how much, is saved per room. compile.py --review shows
the writer only those decisions, so the next program is written against its own mistakes (a DAgger-like step, in code).

The share of decisions where the planner disagrees by more than `--margin` is also a measure of how much a slow thinker
is still needed beside the program (experiment 5 follows it over rounds).

Run:  python -m fastenough.research.fire.critic --task fire --program <policy.py> --first 100 --rooms 1 --samples 4 \\
          --bases reflex+batch --out <folder>     (writes <folder>/review_NNN.json)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from fastenough.research.fire.oracle import FairOracle
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.programs import MAX_IDLE, RULE_KEYS, load_program
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe, say
from fastenough.research.fire.compile import KEEP


def plain(command):
    """A command as the replay takes it: a tuple (a program may answer a list)."""
    return tuple(command) if isinstance(command, (list, tuple)) else command


def review_room(task: str, program, room: int, critic: FairOracle, max_decisions: int = 25, margin: float = 0.01) -> dict:
    """Play `room` with the program; before each of its first `max_decisions` commands, ask the planner. The rest of the
    episode is played by the program with no planner (it is still scored)."""
    began = time.perf_counter()
    env = FireLab3DEnv(level=2, task=task, realistic_bg=False)
    skills = Skills(env)
    try:
        env.reset(seed=room)
        skills.start()
        session = Session(skills)
        first = session.observe()
        policy = program.Policy({k: first[k] for k in RULE_KEYS})
        prefix, decisions, idle = [], [], 0
        while not skills.over:
            obs = session.observe()
            try:
                command = policy.decide(obs)
            except Exception:  # pylint: disable=broad-except  # as run_program: a mistake costs a tick, not the episode
                command = ("wait", 1)
            if command is None:
                break
            command = plain(command)
            if len(decisions) < max_decisions:
                menu = [c for c in session.legal(obs) if c[0] != "wait"] + [("wait", 10)]
                scored = {c: critic.expect(room, prefix, c)[0] for c in menu}
                mine = scored[command] if command in scored else critic.expect(room, prefix, command)[0]
                best = max(scored, key=scored.get)
                options = [say(c, obs) for c in menu]
                state = [line for line in describe(obs, options, session.history).split("\n") if line.startswith(KEEP)]
                decisions.append({"tick": obs["tick"], "state": state, "program": say(command, obs) if command in menu else str(command),
                                  "program_expected": round(mine, 4), "planner": say(best, obs), "planner_expected": round(scored[best], 4),
                                  "gap": round(scored[best] - mine, 4), "disagree": scored[best] - mine > margin})
            result = session.do(command)
            prefix.append(command)
            idle = idle + 1 if skills.ticks == obs["tick"] else 0
            if idle >= MAX_IDLE:
                session.do(("wait", 1))
                prefix.append(("wait", 1))
                idle = 0
            del result
        reviewed = len(decisions)
        return {"task": task, "room": room, "score": round(skills.score(), 4), "ticks": skills.ticks,
                "reviewed": reviewed, "disagree": sum(d["disagree"] for d in decisions),
                "share_disagree": round(sum(d["disagree"] for d in decisions) / reviewed, 4) if reviewed else 0.0,
                "lost": round(sum(d["gap"] for d in decisions if d["disagree"]), 4), "decisions": decisions,
                "seconds": round(time.perf_counter() - began, 1)}
    finally:
        env.close()


def render_reviews(paths, max_shown: int = 8) -> str:
    """The reviews as text for the writer: per room the score, then the decisions where the planner disagreed most."""
    out = []
    for path in paths:
        r = json.loads(Path(path).read_text(encoding="utf-8"))
        out.append(f"## Room {r['room']}: your program scored {r['score']:.3f}; the planner disagreed at {r['disagree']} of "
                   f"{r['reviewed']} decisions (expected loss there {r['lost']:.3f})")
        worst = sorted((d for d in r["decisions"] if d["disagree"]), key=lambda d: -d["gap"])[:max_shown]
        for d in sorted(worst, key=lambda d: d["tick"]):
            out.append("\n".join(d["state"]) + f"\nYour program chose: {d['program']} (expected final score {d['program_expected']:.3f})"
                       f"\nThe planner would choose: {d['planner']} (expected {d['planner_expected']:.3f})")
    return "\n\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="fire")
    ap.add_argument("--program", required=True)
    ap.add_argument("--first", type=int, default=100)
    ap.add_argument("--rooms", type=int, default=1)
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--bases", nargs="+", default=["reflex+batch"])
    ap.add_argument("--max-decisions", type=int, default=25)
    ap.add_argument("--margin", type=float, default=0.01, help="a disagreement: the planner's best is this much better")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    program = load_program(args.program)
    critic = FairOracle(args.task, tuple(args.bases), args.samples)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        for room in range(args.first, args.first + args.rooms):
            r = review_room(args.task, program, room, critic, args.max_decisions, args.margin)
            (out / f"review_{room:03d}.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
            print({k: v for k, v in r.items() if k != "decisions"}, flush=True)
    finally:
        critic.env.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
