# Results of the seven tasks

What each folder here holds. How each result was made and what it means is in
[TASKS.md](../../TASKS.md). The section number is given beside each folder.

In every csv, one row is one agent in one room. A room is a seed: the same number is the same room for every agent.
Score = the value banked on the safe strip / the value on the floor at the start.

## The agents that need no model

| folder or file | what is in it | TASKS.md |
|---|---|---|
| `all_tasks_rooms_0/`, `all_tasks_rooms_50/` | rooms 0-49 and 50-99 of every task: `random`, `reflex` and each task's fast rules (`<task>_NNN.csv`); the same rules with batching, `<rule>+batch` (`<task>_batch_000.csv`); more fire rules (`fire_fastrules_000.csv`) | 7, 10 |
| `all_tasks_rooms_0_forgood/`, `all_tasks_rooms_50_forgood/` | the extinguisher before the change of section 8, when floor put out stayed out | 8 |
| `rooms_0_49_della_tridao.csv`, `ablations_rooms_0_49_della_tridao.csv` | the first measurements of alarm and glass, and their rule ablations | 4 |
| `more_ablations/`, `more_stronger/` | how the settings of wind, flood, people and the extinguisher were chosen | 6 |

## The oracles (search at every decision; slow)

| folder | what is in it | TASKS.md |
|---|---|---|
| `oracle/` | the oracle with the plain rules as bases. It replays the room's one true future, so it is an upper bound and not something a robot can do | 7 |
| `oracle_batch/` | the same oracle with the batched rules as bases | 10 |
| `oracle_fair/` | the fair oracle (`fair_oracle_4`). It searches 4 imagined futures that redraw what is not yet known, so it knows nothing a program could not. `base_score` is the score of its base rule in that room | 10 |
| `oracle_forgood/` | the oracle on the extinguisher before section 8 | 8 |
| `planner_games/` | the fair oracle on training rooms 100-109 (`<task>_1NN.csv`), and its saved games (`<task>/room_NNN_model.jsonl`, with the score it expected at each decision; like all saved games, not in git, but each prompt in `compiled_planner/` shows them as the writer saw them). These games are what the planner-taught programs learned from | 10 |

## Programs written by Opus (the written-program method)

Each folder holds, per round: the prompt sent (`prompt_roundN.md`), the reply (`reply_roundN.md`), the program
(`policy_roundN.py`), the cost and the audit (`compile_roundN.json`), and its scores on validation rooms 110-119
(`validation_roundN.json`). The round that did best on validation then played the test rooms (`rooms_0_49.json`,
`rooms_50_99.json`).

| folder | teacher: whose games the program learned from | TASKS.md |
|---|---|---|
| `compiled/` | Haiku, on alarm and glass. The first try: every reply ran out of tokens, so there is no program | 5 |
| `compiled_v2/` | Haiku, on alarm and glass | 5 |
| `compiled_more/` | Haiku, on fire, wind, flood, people and the extinguisher (`extinguisher_forgood` is from before section 8) | 6, 7, 8 |
| `compiled_planner/` | the fair oracle (`planner_games/`), on all seven tasks | 10 |

## Model agents

| folder | what is in it | TASKS.md |
|---|---|---|
| `models/logs/` | logs of Haiku and Opus playing alarm and glass. Their rows are in `../firelab_sim/tasks_{haiku,opus}_<task>/` | 5 |

Added Dec 2 (TASKS.md section 12):

| folder | what is in it |
|---|---|
| `composed/` | the fast rules on combo and burst, rooms 0-99 |
| `composed_transfer/` | experiment 3: programs of one task playing combo or burst |
| `keep_learning/<start>_to_<task>/` | experiments 4 and 5: each round's program, the critic's reviews, tests on rooms 0-99 |
| `router/` | experiment 2: one csv per task, router, think time and room; `compiled_*/` the routers Opus wrote |
| `plots/` | experiment 1's plot and its table (Opus's own rows are in `../firelab_sim/think_<task>_<s>s/`) |

