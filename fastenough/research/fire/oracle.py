"""The oracle: an agent that knows the future, for every task. It measures how much there is to gain by thinking.

A room is deterministic: the fire, the items, the alarm's deadline, the wind's turn, the water and the embers all come
from streams seeded by the room number, and none of them depends on the robot (except what the extinguisher puts out,
which is replayed too). So the real simulator can be asked "what happens if I do this?" by replaying the episode from
reset. At every decision the oracle:
  1. replays its commands so far from reset;
  2. for each command on the menu (fastenough.tasks.fire.interface.Session.legal) and for "stop choosing", plays
     that command and then lets a base agent finish the episode (the reflex, and the task's fast-rule variant),
     replaying from reset each time, and keeps the best final score;
  3. adds the best command (ties go to the first on the menu, which lists items by value, as the reflex chooses) and
     decides again; if letting a base finish from here beats every command on the menu, it does that instead.
This is a rollout policy: it scores at least as well as its base agents, room by room (up to ties broken the same
way). It is not the best possible play, only a strong one with full knowledge of the room's future, so the gap
between it and the reflex is a lower bound on what thinking could gain. Clock off; it costs CPU, no model.

The fair oracle (--samples K, class FairOracle; TASKS.md section 10) does the same search without the room's future:
it replays the room's real past up to the decision, then redraws everything not yet known there (the fire's spread,
the embers, the flood's spread, the alarm's deadline if the alarm has not gone off, the wind's turn if it has not
turned, every later stage of every running clock in the timed task) from K fresh streams, and keeps the command with the best mean final score over those K futures (the same K
for every command at a decision). The episode it plays is the real one. Its gap to the oracle is what knowing the
future is worth; its gap to the reflex is what looking ahead can gain without it.

Run: python -m fastenough.research.fire.oracle --task wind --first 0 --rooms 10 --out oracle_wind_000.csv
"""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.alarm import NEVER

import fastenough.tasks.fire  # noqa: F401
from fastenough.research.fire.run_tasks import VARIANT, run_agent
from fastenough.tasks.fire.env import TASKS, FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe, say

COLUMNS = ["task", "room", "agent", "score", "ticks", "decisions", "episodes", "base", "base_score", "seconds"]


class Oracle:
    """Replays one room of one task as often as asked."""

    def __init__(self, task: str, bases: tuple[str, ...]) -> None:
        self.env = FireLab3DEnv(level=2, task=task, realistic_bg=False)
        self.skills = Skills(self.env)
        self.task, self.bases, self.episodes = task, bases, 0
        self.idle = False  # the last command replayed took no tick: the room refused it at once and nothing changed

    def replay(self, room: int, prefix: list) -> Session:
        self.env.reset(seed=room)
        self.skills.start()
        session, self.idle = Session(self.skills), False
        for command in prefix:
            if self.skills.over:
                break
            before = self.skills.ticks
            session.do(command)
            self.idle = self.skills.ticks == before
        self.episodes += 1
        return session

    def finish(self, room: int, prefix: list, base: str) -> float:
        """The final score of: the commands of `prefix`, then `base` until the end."""
        self.replay(room, prefix)
        if not self.skills.over:
            run_agent(self.skills, base, room)
        return self.skills.score()

    def value(self, room: int, prefix: list) -> tuple[float, str]:
        """The best final score over the bases after `prefix`, and the base that gets it."""
        return max((self.finish(room, prefix, b), b) for b in self.bases)

    def play(self, room: int, max_decisions: int = 60) -> dict:
        began, self.episodes = time.perf_counter(), 0
        base_score, base = self.value(room, [])
        prefix: list = []
        best_base = base
        for _ in range(max_decisions):
            session = self.replay(room, prefix)
            if self.skills.over:
                break
            menu = [c for c in session.legal() if c[0] != "wait"] + [("wait", 10)]
            stop_score, stop_base = self.value(room, prefix)
            best = None
            for command in menu:  # the menu lists items by value first, so ties go to the reflex's own choice
                score, b = self.value(room, prefix + [command])
                if self.idle:
                    continue  # refused at once (an item with a person in the bag): no tick, nothing changed. Added Dec 18:
                    #           it tied with stopping, ties go on, and the same refused command was chosen up to the limit
                if best is None or score > best[0]:
                    best = (score, command, b)
            if best is None or best[0] < stop_score:
                best_base = stop_base  # no command on the menu does as well as letting the base finish
                break
            best_base = best[2]
            prefix.append(best[1])
        # the episode as played: the chosen commands, then the base that was best at the end
        final = self.finish(room, prefix, best_base)
        return {"task": self.task, "room": room, "agent": "oracle", "score": round(final, 4), "ticks": self.skills.ticks,
                "decisions": len(prefix), "episodes": self.episodes, "base": best_base, "base_score": round(base_score, 4),
                "seconds": round(time.perf_counter() - began, 1)}


class FairOracle(Oracle):
    """The oracle without the room's future: every look ahead runs in K redrawn futures (module docstring)."""

    def __init__(self, task: str, bases: tuple[str, ...], samples: int, games: Path | None = None) -> None:
        super().__init__(task, bases)
        self.samples, self.games = samples, games

    def redraw(self, room: int, decision: int, sample: int) -> None:
        """Replace what is not known at this tick by draws of its own (the past, already replayed, stays)."""
        env = self.skills.inner
        tick = env._tick
        seed = [room, 1000 + decision, sample]
        env.fire.rng = np.random.default_rng(seed + [0])
        if env.wind is not None:
            env.wind.rng = np.random.default_rng(seed + [1])
            if not env.wind.turned(tick):
                r, rng = env.wind.rules, np.random.default_rng(seed + [2])
                env.wind.turn_at = int(rng.integers(max(r.earliest, tick + 1), max(r.latest, tick + 1) + 1))
                others = [d for d in ("east", "west", "north", "south") if d != env.wind.first]
                env.wind.then = others[int(rng.integers(len(others)))]
        if env.flood is not None:
            env.flood.rng = np.random.default_rng(seed + [3])
            r = env.flood.rules
            if r.onset is not None and not env.flood.started(tick):  # the burst task: when and where are unknown
                rng = np.random.default_rng(seed + [5])
                env.flood.leak = env.flood.floor[int(rng.integers(len(env.flood.floor)))]
                env.flood.start_at = int(rng.integers(max(r.onset[0], tick + 1), max(r.onset[1], tick + 1) + 1))
        if env.alarm is not None and not env.alarm.on(tick):
            r, rng = env.alarm.rules, np.random.default_rng(seed + [4])
            low = max(r.earliest, tick + r.warning + 1)  # not gone off yet: it goes off after now
            env.alarm.deadline = int(rng.integers(low, max(r.latest, low) + 1))
            if r.chance < 1.0:  # the lockdown task: is there an alarm at all? The chance, given it has not sounded yet
                left = max(0, r.latest - low + 1) / (r.latest - r.earliest + 1)
                present = r.chance * left / (r.chance * left + 1.0 - r.chance) if left > 0 else 0.0
                if rng.random() >= present:
                    env.alarm.deadline = NEVER
        if env.timed is not None:  # the stage each clock is in is known and stays; every later stage is drawn again
            env.timed.redraw(tick, env.items.where, seed + [5])

    def trial(self, room: int, prefix: list, command, base: str, sample: int) -> float:
        """The final score of: the real `prefix`, then (in redrawn future `sample`) `command` if any, then `base`."""
        session = self.replay(room, prefix)
        if self.skills.over:
            return self.skills.score()
        self.redraw(room, len(prefix), sample)
        if command is not None:
            before = self.skills.ticks
            session.do(command)
            self.idle = self.skills.ticks == before
        if not self.skills.over:
            run_agent(self.skills, base, room)
        return self.skills.score()

    def expect(self, room: int, prefix: list, command) -> tuple[float, str]:
        """The best mean over the K futures, over the bases, and the base that gets it."""
        return max((float(np.mean([self.trial(room, prefix, command, b, k) for k in range(self.samples)])), b)
                   for b in self.bases)

    def play(self, room: int, max_decisions: int = 60) -> dict:
        began, self.episodes = time.perf_counter(), 0
        prefix: list = []
        notes: list = []  # per decision: (expected score of the command chosen, expected score of letting the base finish)
        best_base, base_score = self.bases[0], None
        for _ in range(max_decisions):
            session = self.replay(room, prefix)
            if self.skills.over:
                break
            menu = [c for c in session.legal() if c[0] != "wait"] + [("wait", 10)]
            stop_score, stop_base = self.expect(room, prefix, None)
            if base_score is None:
                base_score = stop_score
            best = None
            for command in menu:
                score, b = self.expect(room, prefix, command)
                if self.idle:
                    continue  # as in Oracle.play: a command the room refuses at once is not a choice
                if best is None or score > best[0]:
                    best = (score, command, b)
            if best is None or best[0] < stop_score:
                best_base = stop_base
                break
            best_base = best[2]
            prefix.append(best[1])
            notes.append((best[0], stop_score))
        final = self.finish(room, prefix, best_base)  # the real room: no redraw
        if self.games is not None:
            self.save(room, prefix, notes, best_base)
        return {"task": self.task, "room": room, "agent": f"fair_oracle_{self.samples}", "score": round(final, 4),
                "ticks": self.skills.ticks, "decisions": len(prefix), "episodes": self.episodes, "base": best_base,
                "base_score": round(base_score or 0.0, 4), "seconds": round(time.perf_counter() - began, 1)}


    def save(self, room: int, prefix: list, notes: list, base: str) -> None:
        """The episode as played, in run_rooms.py's game format (room_NNN_model.jsonl), for compile.py --teacher planner:
        one thought per command the oracle chose, with its menu and expected scores, then the base agent's commands."""
        from fastenough.research.fire.model_agents import _entry  # pylint: disable=import-outside-toplevel
        from fastenough.research.fire.run_rooms import save_game  # pylint: disable=import-outside-toplevel
        session = self.replay(room, [])
        thoughts, log = [], []
        for command, (expected, rule_expected) in zip(prefix, notes):
            if self.skills.over:
                break
            obs = session.observe()
            menu = [c for c in session.legal(obs) if c[0] != "wait"] + [("wait", 10)]
            options = [say(c, obs) for c in menu]
            thoughts.append({"tick": obs["tick"], "text": describe(obs, options, session.history), "options": options,
                             "choice": menu.index(command) if command in menu else None, "expected": round(expected, 4),
                             "rule_expected": round(rule_expected, 4), "measured_s": 0.0, "charged": 0, "command": list(command)})
            log.append(_entry(command, session, session.do(command)))
        if not self.skills.over:
            log += run_agent(self.skills, base, room)
        end = {"score": round(self.skills.score(), 4), "ticks": self.skills.ticks,
               "health": self.skills.info.get("health", 100.0)}
        save_game(self.games / f"room_{room:03d}_model.jsonl", {"task": self.task, "agent": f"fair_oracle_{self.samples}",
                  "base": base, "room": room}, thoughts, log, end)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="fire", choices=TASKS)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=10)
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", type=int, default=0, help="K > 0: the fair oracle, K redrawn futures per look ahead")
    ap.add_argument("--games", default=None, help="fair oracle: also save each episode here, for compile.py --teacher planner")
    ap.add_argument("--bases", nargs="+", default=None, help="base agents (default: the reflex and the task's fast rule)")
    args = ap.parse_args(argv)
    bases = tuple(args.bases) if args.bases else ("reflex",) + ((VARIANT[args.task],) if VARIANT[args.task] else ())
    oracle = FairOracle(args.task, bases, args.samples, Path(args.games) if args.games else None) if args.samples > 0 else Oracle(args.task, bases)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for room in range(args.first, args.first + args.rooms):
            row = oracle.play(room)
            writer.writerow(row)
            f.flush()
            print(row, flush=True)
    oracle.env.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
