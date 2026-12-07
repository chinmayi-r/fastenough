"""Dec 2: the jobs to play again after the walking fix (A125, found by Chinmayi: a step in water or with a person took
about 15 ticks while an agent was told 8; skills._drive now asks for `slow` times what is left). Every stored result of
the tasks with slow walking (flood, people, burst, combo) is played again with the same agents, rooms and programs; no
program is rewritten. A file written after the marker (the moment the fix reached della) is new already and is skipped.

Writes one shell command per line on stdout; walk_fix.sh runs them. Reads nothing but file names, csv rows and the
`program` field of the validation files.

Run:  python fastenough/research/fire/scripts/walk_fix_jobs.py <python> <marker file> > logs/walk_fix/jobs.txt
"""

import csv
import glob
import json
import os
import re
import sys

PY, MARKER = sys.argv[1], sys.argv[2]
SINCE = os.path.getmtime(MARKER)
R = "fastenough/research/fire/results/tasks"
SLOW = ("flood", "people", "burst", "combo")
BASES = {"flood": "reflex+batch reflex_wet+batch", "people": "reflex_items_first+batch reflex+batch",
         "burst": "reflex+batch reflex_wet+batch", "combo": "reflex+batch reflex_step+batch"}
LOG = "logs/walk_fix"
jobs = []


def stale(path):
    return not os.path.exists(path) or os.path.getmtime(path) < SINCE


def name(path):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", path.replace(R + "/", ""))


def add(path, command):
    if stale(path):
        jobs.append(f"{command} > {LOG}/{name(path)}.log 2>&1")


# 1. the fast rules: same agents and rooms as the stored file (its "main" rows)
for t in SLOW:
    for path in sorted(glob.glob(f"{R}/all_tasks_rooms_*/{t}_*.csv") + glob.glob(f"{R}/composed/{t}_*.csv")):
        rows = [r for r in csv.DictReader(open(path)) if r.get("setting", "main") == "main"]
        if not rows:
            continue
        agents = " ".join(dict.fromkeys(r["agent"] for r in rows))
        rooms = sorted({int(r["room"]) for r in rows})
        add(path, f"{PY} -m fastenough.research.fire.run_tasks --task {t} --first {rooms[0]} --rooms {len(rooms)} "
                  f"--agents {agents} --out {path}")

# 2. the oracles: one room per file (oracle_fair, oracle_batch) or ten (oracle)
for t in SLOW:
    for kind, extra in (("oracle_fair", f"--samples 4 --bases {BASES[t]}"), ("oracle_batch", f"--bases {BASES[t]}"),
                        ("oracle", "")):
        for path in sorted(glob.glob(f"{R}/{kind}/{t}_[0-9][0-9][0-9].csv")):
            first = int(path[-7:-4])
            n = 10 if kind == "oracle" else 1
            add(path, f"{PY} -m fastenough.research.fire.oracle --task {t} --first {first} --rooms {n} {extra} --out {path}")


# 3. every stored program on its rooms: the validation files name their program
def program_job(path, task, items=8, layout="one"):
    d = json.load(open(path))
    rooms = sorted(int(k) for k in d["rooms"])
    add(path, f"{PY} -m fastenough.tasks.fire.validate --task {task} --program {d['program']} --first {rooms[0]} "
              f"--rooms {len(rooms)} --items {items} --layout {layout} --out {path}")


for t in SLOW:
    for path in glob.glob(f"{R}/compiled_planner/{t}/rooms_*.json") + glob.glob(f"{R}/compiled_more/{t}/rooms_*.json"):
        program_job(path, t)
for t in ("burst", "combo"):
    for path in glob.glob(f"{R}/composed_transfer/*_on_{t}_rooms_*.json"):
        program_job(path, t)
for path in glob.glob(f"{R}/keep_learning/*/round*_rooms_*.json"):
    task = re.search(r"round\d_([a-z]+)_rooms", path).group(1)
    if task in SLOW:
        program_job(path, task)
for path in glob.glob(f"{R}/route_or_plan/burst_program_w*_rooms_0.json"):
    program_job(path, "burst")
for path in glob.glob(f"{R}/other_rooms/*.json"):
    task, cond = re.search(r"other_rooms/([a-z]+)_([a-z0-9]+)_rooms", path).groups()
    if task in SLOW:
        items, layout = (int(cond[5:]), "one") if cond.startswith("items") else (8, cond)
        program_job(path, task, items, layout)

# 4. the routers on burst (the fire program; the fair oracle as the planner)
for path in sorted(glob.glob(f"{R}/router/burst_*_T*_[0-9][0-9][0-9].csv") + glob.glob(f"{R}/route_or_plan/burst_router_w*_T*_*.csv")):
    rows = list(csv.DictReader(open(path)))
    m = re.search(r"/burst_(.+)_T(\d+)_(\d{3})\.csv$", path)
    router, T, room = m.group(1), m.group(2), int(m.group(3))
    if router.startswith("router_w"):
        spec = f"{R}/route_or_plan/burst_{router}/router.py"
    elif router == "compiled":
        spec = f"{R}/router/compiled_burst/router.py"
    elif "_" in router:  # model_opus, self_haiku: model:claude-opus-5-5 ...
        kind, who = router.split("_", 1)
        spec = f"{kind}:claude-{who}-5-5"
    else:
        spec = router
    key = 'KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" ' if ":" in spec else ""
    add(path, f"{key}{PY} -m fastenough.research.fire.router --task burst --program $PROGRAM --router {spec} --think-ticks {T} "
              f"--first {room} --rooms 1 --samples 4 --bases reflex+batch --out {path}")

print("\n".join(jobs))
print(f"{len(jobs)} jobs", file=sys.stderr)
