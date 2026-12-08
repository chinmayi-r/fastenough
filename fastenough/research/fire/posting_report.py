"""Read a run of the posting agent (model_agents.model_posting) and say when the picks arrived.

For every model call the run's game files hold: the second the first visible text arrived, each pick with the second it
could first be read, the seconds of the whole call, and the tokens. This prints the middle, least and most of each,
how often the first pick was also the last, and the cost.

Run: python -m fastenough.research.fire.posting_report --tag <the run's tag>
"""

from __future__ import annotations

import argparse
import json
import statistics

from fastenough.research.fire.models import cost_usd
from fastenough.research.fire.run_rooms import RUNS


def calls(tag: str) -> list:
    """Every model call of the run, as the records the agent wrote, with the room and the model added."""
    out = []
    for path in sorted((RUNS / tag / "games").glob("room_*_model_posting.jsonl")):
        head = {}
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row["type"] == "episode":
                head = row
            elif row["type"] == "thought":
                out.append({**row, "room": path.name.split("_")[1], "model": head.get("model", "")})
    return out


def spread(label: str, values: list) -> str:
    values = [v for v in values if v is not None]
    if not values:
        return f"{label:42s} none"
    return f"{label:42s} middle {statistics.median(values):6.2f}   least {min(values):6.2f}   most {max(values):6.2f}   (n={len(values)})"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", required=True)
    args = ap.parse_args(argv)
    rows = calls(args.tag)
    if not rows:
        print("no posting calls found under", RUNS / args.tag / "games")
        return 1
    with_pick = [r for r in rows if r["posts"]]
    print(f"calls {len(rows)} in {len({r['room'] for r in rows})} rooms; with at least one pick {len(with_pick)}; "
          f"no answer {sum(r['choice'] is None for r in rows)}")
    print(spread("seconds to the first visible text", [r["first_text_s"] for r in rows]))
    print(spread("seconds to the first pick", [r["posts"][0][0] for r in with_pick]))
    print(spread("seconds to the last pick", [r["posts"][-1][0] for r in with_pick]))
    print(spread("seconds for the whole call", [r["measured_s"] for r in rows]))
    print(spread("seconds before any thinking block began", [(r.get("first_block_s") or {}).get("thinking") for r in rows]))
    print(spread("picks posted in one call", [len(r["posts"]) for r in rows]))
    print(f"first pick was also the last pick: {sum(r['first_pick_is_last'] for r in with_pick)} of {len(with_pick)}")
    tokens = sum(r["tokens_in"] for r in rows), sum(r["tokens_out"] for r in rows)
    dollars = cost_usd(rows[0]["model"] or "fake", *tokens)
    print(f"tokens in {tokens[0]}, out {tokens[1]}; cost {dollars:.3f} dollars; {dollars / len(rows):.4f} a call")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
