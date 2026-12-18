"""Tests for the playbook arm of TASKS.md section 14 (a program or instructions?). No network.

The writer is a stand-in; one 6-item room is built for the live player (a few seconds).
Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/research/fire/tests/test_playbook.py
"""

import csv
import json

import pytest

import fastenough.tasks.fire  # noqa: F401
from fastenough.research.fire import playbook as pb
from fastenough.research.fire.compile import compile_round
from fastenough.research.fire.model_agents import ASK, model_every_command, with_playbook
from fastenough.research.fire.models import Fake
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.skills import Skills

RULES = "Take the most valuable item the fire will reach first. " * 5


def test_the_prompt_has_the_text_the_games_and_the_last_round_but_no_api():
    prompt = pb.build_prompt("## Room 100", "Time: tick 0", previous="old rules", validation={"mean": 0.5}, task="burst")
    for part in ("Time: tick 0", "## Room 100", "old rules", '"mean": 0.5', "the burst task", "at most 400 words"):
        assert part in prompt
    assert "class Policy" not in prompt and "API" not in prompt
    assert "```text" in pb.SYSTEM and "language model" in pb.SYSTEM


def test_the_playbook_is_the_last_text_block_and_is_checked_for_length():
    reply = "Games show X.\n```text\nfirst\n```\nthen\n```text\n" + RULES + "\n```"
    assert pb.extract(reply).strip() == RULES.strip()
    assert pb.extract("no fence at all") == "no fence at all\n"
    assert pb.audit(RULES) == [] and pb.audit("too few") and pb.audit("word " * 700)


def test_a_playbook_round_writes_the_playbook_not_a_program(tmp_path):
    record = compile_round(tmp_path, 1, "## Room 100", full_text="Time: tick 0", output="playbook",
                           caller=lambda prompt: "Notes.\n```text\n" + RULES + "\n```")
    assert record["accepted"] and record["output"] == "playbook" and record["words"] == len(RULES.split())
    assert (tmp_path / "playbook_round1.txt").read_text().strip() == RULES.strip()
    assert not (tmp_path / "policy_round1.py").exists() and "class Policy" not in (tmp_path / "prompt_round1.md").read_text()
    bad = compile_round(tmp_path / "b", 1, "## Room 100", full_text="t", output="playbook", caller=lambda p: "```text\nshort\n```")
    assert not bad["accepted"] and "too short" in bad["audit"][0]


def test_the_live_player_gets_the_playbook_on_every_call():
    assert with_playbook(None) == ASK and with_playbook("") == ASK
    assert with_playbook(" rule one \n").startswith(ASK) and with_playbook(" rule one \n").endswith("rule one")
    env = FireLab3DEnv(level=2, num_items=6, realistic_bg=False)
    try:
        skills = Skills(env)
        env.reset(seed=3)
        skills.start()
        model = Fake(0, seconds=0.0)
        model_every_command(Session(skills), model, call_time="declared", declared_seconds=0.0, playbook=RULES)
        assert model.asked and all(instr == with_playbook(RULES) for *_, instr in model.asked)
        env.reset(seed=3)
        skills.start()
        plain = Fake(0, seconds=0.0)
        model_every_command(Session(skills), plain, call_time="declared", declared_seconds=0.0)
        assert all(instr == ASK for *_, instr in plain.asked)
    finally:
        env.close()


def test_validation_rows_become_the_file_round_two_is_shown(tmp_path):
    with (tmp_path / "rows_110.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["room", "agent", "sim", "health", "commands", "sim_ticks"])
        w.writeheader()
        w.writerow({"room": 111, "agent": "model", "sim": 0.4, "health": 0.0, "commands": 3, "sim_ticks": 90})
        w.writerow({"room": 110, "agent": "model", "sim": 0.8, "health": 60.0, "commands": 5, "sim_ticks": 200})
        w.writerow({"room": 110, "agent": "reflex", "sim": 0.1, "health": 60.0, "commands": 5, "sim_ticks": 200})
    out = tmp_path / "v.json"
    assert pb.main(["--rows", str(tmp_path), "--out", str(out)]) == 0
    record = json.loads(out.read_text())
    assert record["mean"] == pytest.approx(0.6) and record["deaths"] == 1 and list(record["rooms"]) == ["110", "111"]
