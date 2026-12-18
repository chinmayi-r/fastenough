"""Experiment 2 (TASKS.md section 11): a fast program, a slow planner, and a router that decides when to think.

At every decision the program proposes a command. The router then says whether to stop and ask the planner (the fair
oracle, K redrawn futures, no knowledge of the future). Thinking is not free: the robot stands still for `think_ticks`
(the clock is on), then the planner chooses the command from the state it finds. Otherwise the program's command is done.

Routers:
  never     the program alone
  always    the planner at every decision (each call charged)
  new       a simple rule: think at the first decision and whenever something new happens (a hazard appears in the
            observation, the alarm goes off, the wind turns, health drops, or the last command failed)
  oracle    think exactly where thinking pays: where the planner's best command is expected to beat the program's by
            more than `margin` (an upper bound; finding that out is itself the planner's work, so it is not charged)
  model:<id>  a language model is the router (Dec 2): before each command it is asked "do the program's command now,
            or stop and ask the planner?"; its own answer is charged too (the robot stands while it answers)
  self:<id>   one model decides for itself (Liane's question): it is shown the whole menu plus "stop and ask the
            planner", with the program's proposal as a hint, and either picks a command or calls the planner
  <file>    a compiled router: a Python file with `class Router` (`__init__(rules)`, `think(obs, proposed) -> bool`),
            written by Opus from the critic's reviews of the program (write_router below; same rules as a program)

Tom's question (Dec 1) is whether routing is easier to learn than planning: the compiled router and the compiled
program are written by the same writer from the same training rooms.

Run:  python -m fastenough.research.fire.router --task burst --program <policy.py> --router new --think-ticks 50 \\
          --first 0 --rooms 1 --samples 4 --bases reflex+batch --out <file.csv>
      python -m fastenough.research.fire.router --write --task burst --program <policy.py> --review <review_*.json> \\
          --out <folder>       (through Terry's gateway; writes router.py there)
"""

from __future__ import annotations

import argparse
import os
import csv
import json
import sys
import time
from pathlib import Path

from fastenough.research.fire.critic import plain
from fastenough.research.fire.oracle import FairOracle
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.programs import MAX_IDLE, RULE_KEYS, audit_program, load_program
from fastenough.tasks.fire.skills import Skills

HAZARDS = ("alarm", "glass", "wind", "flood", "people", "extinguisher")
COLUMNS = ["task", "room", "router", "think_ticks", "score", "ticks", "decisions", "thinks", "ticks_thinking", "health", "seconds",
           "router_calls", "router_ticks", "router_cost", "own_commands"]
ROUTE_ASK = ("A fast program has proposed the robot's next command. Decide whether to do it now, or to stop and ask a slow "
             "planner, which tries every command in several imagined futures and is usually better, but the robot stands "
             "still while it plans and the fire keeps spreading. Your own answer also takes time. Choose the option that "
             "will bank the most value before the episode ends.")
SELF_ASK = ("Choose the robot's next command yourself, or stop and ask a slow planner, which tries every command in several "
            "imagined futures and is usually better, but the robot stands still while it plans and the fire keeps spreading. "
            "Your own answer also takes time. Choose the option that will bank the most value before the episode ends.")


class ModelRouter:
    """A language model as the router (`model:<id>`) or as a player that may call the planner (`self:<id>`)."""

    def __init__(self, spec: str, call_time: str = "measured", declared_seconds: float = 0.0, model=None) -> None:
        from fastenough.research.fire.models import make_model  # pylint: disable=import-outside-toplevel
        self.mode, name = spec.split(":", 1)
        self.name, self.call_time, self.declared = spec, call_time, declared_seconds
        self.model = model if model is not None else make_model(name)

    def ask(self, session, obs, proposed, think_ticks):
        """-> (think, own command or None, ticks charged, dollars). The robot has not moved yet."""
        from fastenough.research.fire.model_agents import call_cost  # pylint: disable=import-outside-toplevel
        from fastenough.research.fire.models import cost_usd  # pylint: disable=import-outside-toplevel
        from fastenough.tasks.fire.text import describe, say  # pylint: disable=import-outside-toplevel
        planner = f"Stop and ask the slow planner (the robot first stands still {think_ticks} ticks, {think_ticks / 10:.1f} s)"
        hint = f"A fast program proposes: {say(proposed, obs) if isinstance(proposed, tuple) else proposed}."
        if self.mode == "model":
            menu = [None]
            options = [f"Do the program's command now: {say(proposed, obs)}", planner]
            ask = ROUTE_ASK
        else:
            menu = session.legal(obs)
            options = [say(c, obs) for c in menu] + [planner]
            ask = SELF_ASK
        answer = self.model.ask(describe(obs, options, session.history, note=hint), options, ask)
        charged = call_cost(answer, self.call_time, self.declared)["charged"]
        dollars = cost_usd(getattr(self.model, "model", "fake"), answer.tokens_in, answer.tokens_out)
        if answer.choice is None:  # no answer: the program's command stands
            return False, None, charged, dollars
        if answer.choice == len(options) - 1:
            return True, None, charged, dollars
        return False, (menu[answer.choice] if self.mode == "self" else None), charged, dollars



def news(before: dict | None, obs: dict) -> bool:
    """Did something new happen since the last decision (the `new` router's rule)?"""
    if before is None:
        return True
    if any(before.get(h) is None and obs.get(h) is not None for h in HAZARDS):
        return True  # a hazard appeared (the burst)
    a, b = before.get("alarm") or {}, obs.get("alarm") or {}
    w, v = before.get("wind") or {}, obs.get("wind") or {}
    last = obs.get("last_result") or {}
    return bool((b.get("on") and not a.get("on")) or (v.get("turned") and not w.get("turned"))
                or obs["health"] < before["health"] or (last and not last.get("done", True)))


GIVE_UP_THINKS = os.environ.get("FIRELAB_GIVE_UP_THINKS", "1") != "0"  # "0": the old behaviour (stop when the program does)


def play_room(task: str, program, router, room: int, planner: FairOracle, think_ticks: int, margin: float = 0.01) -> dict:
    """One room: the program proposes, the router decides, the planner thinks (charged) when asked."""
    began = time.perf_counter()
    env = FireLab3DEnv(level=2, task=task, realistic_bg=False)
    skills = Skills(env)
    try:
        env.reset(seed=room)
        skills.start()
        session = Session(skills)
        first = session.observe()
        rules = {k: first[k] for k in RULE_KEYS}
        policy = program.Policy(dict(rules))
        live = isinstance(router, ModelRouter)
        compiled = None if isinstance(router, str) or live else router.Router({**rules, "think_ticks": think_ticks})
        prefix, before, idle, decisions, thinks, thinking = [], None, 0, 0, 0, 0
        calls, router_ticks, dollars, own = 0, 0, 0.0, 0
        while not skills.over:
            obs = session.observe()
            try:
                proposed = policy.decide(obs)
            except Exception:  # pylint: disable=broad-except
                proposed = ("wait", 1)
            gave_up = proposed is None
            if gave_up and (router == "never" or not GIVE_UP_THINKS):
                break
            # Dec 18 (TASKS.md section 17): a program that gives up hands the decision to the planner, under every gate
            # but "never" (before, the episode ended there, bag and all; sections 12-13 were played that way)
            proposed = ("wait", 10) if gave_up else plain(proposed)
            mine = None
            if live:
                think, mine, charged, spent = router.ask(session, obs, proposed, think_ticks)
                calls, router_ticks, dollars = calls + 1, router_ticks + charged, dollars + spent
                if charged > 0:
                    skills.wait(charged)  # the robot stands while the router answers
                    prefix.append(("wait", charged))
                    if skills.over:
                        break
            elif router == "never":
                think = False
            elif router == "always":
                think = True
            elif router == "new":
                think = news(before, obs)
            elif router == "oracle":
                menu = [c for c in session.legal(obs) if c[0] != "wait"] + [("wait", 10)]
                best = max(planner.expect(room, prefix, c)[0] for c in menu)
                think = best - planner.expect(room, prefix, proposed)[0] > margin
            else:
                try:
                    think = bool(compiled.think(obs, list(proposed) if isinstance(proposed, tuple) else proposed))
                except Exception:  # pylint: disable=broad-except  # a router that raises does not think
                    think = False
            think = think or gave_up
            before, decisions = obs, decisions + 1
            command = proposed if mine is None else plain(mine)
            own += mine is not None and plain(mine) != proposed
            if think:
                thinks += 1
                if think_ticks > 0:
                    skills.wait(think_ticks)  # standing still while the planner thinks
                    prefix.append(("wait", think_ticks))
                    thinking += think_ticks
                    if skills.over:
                        break
                now = session.observe()
                menu = [c for c in session.legal(now) if c[0] != "wait"] + [("wait", 10)]
                command = max(menu, key=lambda c: planner.expect(room, prefix, c)[0])
            session.do(command)
            prefix.append(command)
            idle = idle + 1 if skills.ticks == obs["tick"] else 0
            if idle >= MAX_IDLE:
                session.do(("wait", 1))
                prefix.append(("wait", 1))
                idle = 0
        return {"task": task, "room": room, "router": router if isinstance(router, str) else (router.name if live else "compiled"),
                "think_ticks": think_ticks, "score": round(skills.score(), 4), "ticks": skills.ticks, "decisions": decisions,
                "thinks": thinks, "ticks_thinking": thinking, "health": skills.info.get("health", 100.0),
                "seconds": round(time.perf_counter() - began, 1), "router_calls": calls, "router_ticks": router_ticks,
                "router_cost": round(dollars, 4), "own_commands": own}
    finally:
        env.close()


ROUTER_SYSTEM = ("You write a deterministic Python class that decides, before each command of a fast rescue-robot program, "
                 "whether to stop and ask a slow planner instead. Return ONE complete Python module in a single ```python "
                 "block defining `class Router` with `__init__(self, rules)` and `think(self, obs, proposed) -> bool`, importing "
                 "only what the API allows, with no model calls and no randomness. Before the code, write at most ten lines on "
                 "what the reviews show. Prefer simple rules that cannot crash.")


def router_prompt(api_doc: str, program_src: str, reviews: list, task: str) -> str:
    """The writer's prompt: the API, the fast program, and every reviewed decision with what thinking would have gained."""
    from fastenough.research.fire.critic import render_reviews  # pylint: disable=import-outside-toplevel
    lines = []
    for r in reviews:
        for d in r["decisions"]:
            lines.append(f"room {r['room']} tick {d['tick']}: program chose {d['program']}; thinking would gain "
                         f"{d['gap']:+.3f} (planner: {d['planner']})")
    return "\n\n".join([
        "# The API the program and the router see\n\n" + api_doc,
        f"# The fast program (it plays the {task} task)\n\n```python\n" + program_src.rstrip() + "\n```",
        "# The setting\n\nBefore each command the program proposes, `Router.think(obs, proposed)` is asked. If it returns "
        "True, the robot stands still for `rules['think_ticks']` ticks (every tick the fire spreads and items burn), then "
        "a slow planner chooses the command from the state it finds; the planner is good (it tries every command in several "
        "imagined futures) but each call costs those ticks. If False, the program's command is done at once. `rules` holds "
        f"the observation's never-changing parts plus `think_ticks` (15 or 50 in the test). `obs` is the observation "
        "(section 3 on) and `proposed` the program's command. Keep memory in `self` if useful; a new Router is made each episode.",
        "# Reviews: every decision of the program on training rooms, with the planner's verdict\n\n"
        "The expected gain of the planner's choice over the program's, in final score (1.0 = everything banked). Gains near "
        "0 mean thinking would have been wasted there. The detailed states of the largest gains follow the list.\n\n"
        + "\n".join(lines) + "\n\n" + render_reviews_from(reviews),
        "# Task\n\nWrite `class Router`: think only where the gain is likely to be worth the ticks spent. Return the whole "
        "module in one ```python block."])


def render_reviews_from(reviews: list, max_shown: int = 5) -> str:
    out = []
    for r in reviews:
        worst = sorted((d for d in r["decisions"] if d["disagree"]), key=lambda d: -d["gap"])[:max_shown]
        for d in worst:
            out.append(f"## Room {r['room']}, tick {d['tick']} (gain {d['gap']:+.3f})\n" + "\n".join(d["state"])
                       + f"\nProgram: {d['program']}\nPlanner: {d['planner']}")
    return "\n\n".join(out)


def write_router(task: str, program_path: str, review_paths: list, out: Path, key_file=None) -> dict:
    """One writer call; router.py is kept only if its audit passes."""
    from fastenough.research.fire.compile import API_DOC, call_writer, extract_module  # pylint: disable=import-outside-toplevel
    out.mkdir(parents=True, exist_ok=True)
    reviews = [json.loads(Path(p).read_text(encoding="utf-8")) for p in review_paths]
    prompt = router_prompt(API_DOC.read_text(encoding="utf-8"), Path(program_path).read_text(encoding="utf-8"), reviews, task)
    (out / "router_prompt.md").write_text(prompt, encoding="utf-8")
    text, usage, seconds = call_writer(prompt, key_file, system=ROUTER_SYSTEM)
    record = {"usage": usage, "seconds": round(seconds, 2), "accepted": False, "prompt_chars": len(prompt)}
    if text is not None:
        (out / "router_reply.md").write_text(text, encoding="utf-8")
        path = out / "router.py"
        path.write_text(extract_module(text), encoding="utf-8", newline="\n")
        record["audit"] = audit_program(path, "Router", ("__init__", "think"))
        record["accepted"] = not record["audit"]
    (out / "router_compile.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="fire")
    ap.add_argument("--program", required=True)
    ap.add_argument("--router", default="never", help="never, always, new, oracle, model:<id>, self:<id>, or the path of a compiled router")
    ap.add_argument("--call-time", default="measured", choices=["measured", "declared"], help="for model:/self: routers")
    ap.add_argument("--seconds-per-call", type=float, default=0.0, help="with --call-time declared")
    ap.add_argument("--think-ticks", type=int, default=50)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=1)
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--bases", nargs="+", default=["reflex+batch"])
    ap.add_argument("--margin", type=float, default=0.01)
    ap.add_argument("--out", required=True)
    ap.add_argument("--write", action="store_true", help="write a router from --review files instead of playing")
    ap.add_argument("--review", nargs="*", default=[])
    args = ap.parse_args(argv)
    if args.write:
        record = write_router(args.task, args.program, args.review, Path(args.out))
        print(json.dumps(record, indent=1))
        return 0 if record["accepted"] else 1
    program = load_program(args.program)
    if args.router in ("never", "always", "new", "oracle"):
        router = args.router
    elif args.router.startswith(("model:", "self:")):
        router = ModelRouter(args.router, args.call_time, args.seconds_per_call)
    else:
        router = load_program(args.router, "Router", ("__init__", "think"))
    planner = FairOracle(args.task, tuple(args.bases), args.samples)
    try:
        with open(args.out, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            for room in range(args.first, args.first + args.rooms):
                row = play_room(args.task, program, router, room, planner, args.think_ticks, args.margin)
                writer.writerow(row)
                f.flush()
                print(row, flush=True)
    finally:
        planner.env.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
