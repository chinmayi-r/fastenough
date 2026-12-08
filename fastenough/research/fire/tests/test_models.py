"""Tests for fastenough.research.fire.models (chunk 8a). No network and no simulator: both models are driven through stand-ins.

Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/research/fire/tests/test_models.py
"""

import urllib.error
from types import SimpleNamespace

import pytest

from fastenough.research.fire.models import Answer, Claude, Fake, Jev, cost_usd, make_model, parse_letter, read_key

OPTIONS = ["get item 3", "go home", "wait 10 ticks"]


def test_read_key_takes_the_first_line_and_parse_letter_finds_the_option(tmp_path):
    key = tmp_path / "key.txt"
    key.write_text("\n  sk-not-a-real-key  \nsecond line\n")
    assert read_key(key) == "sk-not-a-real-key"
    assert [parse_letter(raw, 3) for raw in ("B", "B.", " b ", "Answer: C", "I pick A because B burns", "D", "", "Get it")] == \
           [1, 1, None, 2, 0, None, None, None]


def test_jev_sends_one_choice_question_and_reads_the_letter():
    sent = []

    def transport(body):
        sent.append(body)
        return {"answers": {"action": {"choice": "B", "confidence": 0.9}}, "usage": {"input_tokens": 812, "output_tokens": 1}}

    answer = Jev(transport=transport).ask("THE ROOM", OPTIONS, "Pick the best.")
    assert sent == [{"model": "jev-latest", "state": "THE ROOM", "questions": {"action": {
        "type": "choice", "instructions": "Pick the best.", "criteria": {"A": "get item 3", "B": "go home", "C": "wait 10 ticks"}}}}]
    assert answer[:2] == (1, "B") and (answer.tokens_in, answer.tokens_out, answer.error) == (812, 1, "") and answer.seconds >= 0
    off_menu = Jev(transport=lambda body: {"answers": {"action": {"choice": "Q"}}}).ask("T", OPTIONS, "I")
    assert off_menu.choice is None and off_menu.error == "answer is not one of the options"


def test_jev_gives_no_answer_on_an_error_it_cannot_retry():
    def refused(body):
        raise urllib.error.HTTPError("u", 401, "unauthorized", None, None)

    answer = Jev(transport=refused).ask("T", OPTIONS, "I")
    assert answer.choice is None and answer.stop_reason == "error" and answer.error == "HTTPError 401"


class _Client:
    """Stands in for anthropic.Anthropic: records the request, returns a canned response."""

    def __init__(self, response=None, error=None):
        self.request, self._response, self._error = None, response, error
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.request = kwargs
        if self._error:
            raise self._error
        return self._response


class _Unreadable:
    """A response whose content must not be touched."""

    def __init__(self, stop_reason):
        self.stop_reason, self.usage = stop_reason, SimpleNamespace(input_tokens=900, output_tokens=40)

    @property
    def content(self):
        raise AssertionError("the content was read before the stop reason was checked")


def test_claude_sets_effort_and_nothing_about_thinking_and_reads_only_text_blocks():
    blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=" B\n")]
    client = _Client(SimpleNamespace(stop_reason="end_turn", content=blocks, usage=SimpleNamespace(input_tokens=900, output_tokens=120)))
    answer = Claude(client=client).ask("THE ROOM", OPTIONS, "Pick the best.")
    assert answer == Answer(1, "B", answer.seconds, 900, 120, "end_turn", "")
    request = client.request
    assert request["model"] == "claude-opus-5-5" and request["output_config"] == {"effort": "low"} and request["max_tokens"] == 16000
    assert request["messages"] == [{"role": "user", "content": "THE ROOM"}] and request["system"].startswith("Pick the best.")
    assert not {"thinking", "temperature", "top_p", "tool_choice", "fallbacks"} & set(request)


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_claude_checks_the_stop_reason_before_reading_the_answer(stop_reason):
    answer = Claude(client=_Client(_Unreadable(stop_reason))).ask("T", OPTIONS, "I")
    assert answer.choice is None and answer.stop_reason == stop_reason and answer.error == "no answer: " + stop_reason
    assert (answer.tokens_in, answer.tokens_out) == (900, 40)  # still counted: they are billed


def test_claude_api_error_and_wordy_answer_and_the_rest():
    failed = Claude(client=_Client(error=RuntimeError("boom"))).ask("T", OPTIONS, "I")
    assert failed.choice is None and failed.stop_reason == "error" and failed.error == "RuntimeError"
    wordy = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="none of these")], usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    assert Claude(client=_Client(wordy)).ask("T", OPTIONS, "I").error == "no option letter in the answer"
    assert Fake(1).ask("T", OPTIONS, "I").choice == 1 and Fake(None).ask("T", OPTIONS, "I").choice is None and Fake(7).ask("T", OPTIONS, "I").choice is None
    assert cost_usd("jev-latest", 1_000_000, 5) == pytest.approx(0.042) and cost_usd("claude-opus-5-5", 1_000_000, 100_000) == pytest.approx(6.0)
    assert isinstance(make_model("fake"), Fake)
    with pytest.raises(ValueError):
        make_model("gpt")


class _RateLimited(Exception):
    status_code = 429


def _rate_limit_error():
    return _RateLimited("rate limited")


def test_a_429_is_waited_out_only_as_often_as_allowed(monkeypatch):
    import pytest

    from fastenough.research.fire.models import call_waiting_out_429, rate_wait

    tries, waits = [], []

    def flaky():
        tries.append(1)
        if len(tries) < 3:
            raise _rate_limit_error()
        return "ok", len(tries)

    monkeypatch.setenv("FIRELAB_RATE_RETRIES", "5")
    assert call_waiting_out_429(flaky, sleep=waits.append) == ("ok", 3)  # `began` from the attempt that worked
    assert waits == [60.0, 120.0] and rate_wait(10) == 600.0
    tries.clear()
    monkeypatch.setenv("FIRELAB_RATE_RETRIES", "1")
    with pytest.raises(Exception, match="rate limited"):
        call_waiting_out_429(flaky, sleep=waits.append)
    monkeypatch.delenv("FIRELAB_RATE_RETRIES")
    tries.clear()
    with pytest.raises(Exception, match="rate limited"):  # default: the first 429 stops, as before
        call_waiting_out_429(flaky, sleep=waits.append)


class _Stream:
    """Stands in for the SDK's stream helper: a context manager that yields canned events."""

    def __init__(self, events, final):
        self._events, self._final = events, final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self._events)

    def get_final_message(self):
        return self._final


def _text(piece):
    return SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text=piece))


def test_posts_are_read_from_pieces_and_timed_at_the_piece_that_completed_them():
    from fastenough.research.fire.models import posts_from

    chunks = [(0.4, "PICK"), (0.5, ": B"), (0.6, "\nitem 3 burns first.\nPI"), (1.2, "CK: C\nchecked.\nFINAL: C")]
    assert posts_from(chunks, 3) == [(0.6, 1), (1.2, 2), (1.2, 2)]  # "B" waits one piece: it could have become a word
    assert posts_from([(0.3, "PICK: Q\nFINAL: A")], 3) == [(0.3, 0)] and posts_from([(0.1, "I pick B")], 3) == []
    assert posts_from([(0.2, "PICK: A"), (0.3, "pple")], 3) == []


def test_claude_posting_streams_and_keeps_every_pick_with_its_time():
    usage = SimpleNamespace(input_tokens=900, output_tokens=60)
    events = [SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="thinking")),
              SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="text")),
              _text("PICK: B\n"), _text("item 1 is nearer.\nPICK: A\n"), _text("FINAL: A")]
    client = SimpleNamespace(request=None)

    def stream(**kwargs):
        client.request = kwargs
        return _Stream(events, SimpleNamespace(usage=usage, stop_reason="end_turn"))

    client.messages = SimpleNamespace(stream=stream)
    answer, timing = Claude(client=client).ask_posting("THE ROOM", OPTIONS, "Pick the best.")
    assert client.request["output_config"] == {"effort": "low"} and "PICK: <letter>" in client.request["system"]
    assert "thinking" not in client.request and client.request["model"] == "claude-opus-5-5"
    assert answer.choice == 0 and answer.stop_reason == "end_turn" and (answer.tokens_in, answer.tokens_out) == (900, 60)
    assert [index for _, index in timing["posts"]] == [1, 0, 0] and set(timing["first_block_s"]) == {"thinking", "text"}
    assert timing["first_text_s"] is not None and timing["posts"][0][0] <= timing["posts"][-1][0]
    cut = SimpleNamespace(messages=SimpleNamespace(stream=lambda **k: _Stream(events[:3], SimpleNamespace(usage=usage, stop_reason="max_tokens"))))
    answer, timing = Claude(client=cut).ask_posting("T", OPTIONS, "I")
    assert answer.choice is None and answer.error == "no answer: max_tokens" and [i for _, i in timing["posts"]] == [1]


def test_a_refused_posting_call_says_why_and_the_refused_wording_is_not_the_one_sent():
    from fastenough.research.fire.models import POSTING, POSTING_REFUSED

    assert "reason" not in POSTING.lower() and "reason in a few short lines" in POSTING_REFUSED
    usage = SimpleNamespace(input_tokens=1200, output_tokens=0)
    final = SimpleNamespace(usage=usage, stop_reason="refusal", stop_details=SimpleNamespace(category="reasoning_extraction"))
    sent = {}

    def stream(**kwargs):
        sent.update(kwargs)
        return _Stream([], final)

    answer, timing = Claude(client=SimpleNamespace(messages=SimpleNamespace(stream=stream))).ask_posting("T", OPTIONS, "I")
    assert answer.choice is None and answer.error == "no answer: refusal (reasoning_extraction)" and timing["posts"] == []
    assert sent["system"].endswith(POSTING) and POSTING_REFUSED not in sent["system"]
