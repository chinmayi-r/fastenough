"""One way to ask a language model (chunk 8a): the text of the room and lettered options in, an Answer out.

Two models stand behind it:
  Jev     TypeSafe's "System One" choice model. A port of scripts/jev/client.py (A37): one request carries the
          text as `state` and one `choice` question whose criteria are the lettered options.
  Claude  through the official `anthropic` package, written from the claude-api skill's Python reference
          (read Nov 23). claude-opus-5-5 cannot have thinking switched off, so the request leaves the thinking
          setting out and sets only output_config.effort; no temperature. The stop reason is checked BEFORE the
          answer is read: only "end_turn" is read as an answer. A refusal, a cut-off (max_tokens) or an API error
          is recorded as no answer, and no second model is asked in its place (CR, Nov 23).
A key is given as a file path only; its first line is read, handed to the client, and never printed or stored.
Or, with no key file, Terry's gateway (Nov 25): the key comes from the environment variable KT_ANTHROPIC_KEY, set
only inside the command that runs the agent, and the address from KT_API_BASE. Through the gateway a 429 or a
connection or certificate error stops the run (GatewayStop) instead of being retried, and FIRELAB_BUDGET_USD, if set,
stops a process once its own spending passes that many dollars.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import NamedTuple

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
JEV_URL = "https://api.typesafe.ai/v1/systemone"
# Dollars per million tokens (input, output). Jev: vendor list price, Nov 2026 (A37). Opus 5.5: the claude-api
# skill's table cached Nov 3 2026 (thinking is billed as output). Check both on the day of a run.
# Haiku 5.5: 0.10 and 0.50 for prompts up to 100 000 tokens (same table).
PRICES = {"jev": (0.042, 0.0), "claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.10, 0.50), "fake": (0.0, 0.0)}


# The gateway's address is not kept in the repository (it is public): set KT_API_BASE before a run.


def gateway_url() -> str:
    """The gateway's address, from KT_API_BASE. It is not written in the code because the repository is public."""
    url = os.environ.get("KT_API_BASE")
    if not url:
        raise GatewayStop("KT_API_BASE is not set: export the gateway's address before a run")
    return url


class GatewayStop(RuntimeError):
    """A 429, a connection or certificate error through the gateway, or the spending cap: stop, do not retry."""


def rate_retries() -> int:
    """How many times a 429 from the gateway is waited out before the run stops (FIRELAB_RATE_RETRIES, default 0:
    stop at the first 429). Liane asked for this on Nov 25 2026; certificate and connection errors still stop at once."""
    return int(os.environ.get("FIRELAB_RATE_RETRIES") or 0)


def rate_wait(attempt: int) -> float:
    """Seconds to wait before retry number `attempt` (1, 2, ...): 60, 120, 240, 480, then 600."""
    return min(600.0, 60.0 * 2 ** (attempt - 1))


def call_waiting_out_429(make_call, sleep=time.sleep):
    """make_call() -> (result, began); a 429 (anthropic.RateLimitError) is retried after rate_wait() up to
    rate_retries() times, then re-raised. `began` comes from the attempt that succeeded, so waiting is not thinking."""
    attempt = 0
    while True:
        try:
            return make_call()
        except Exception as e:  # anthropic.RateLimitError carries status_code 429; anything else passes through
            if getattr(e, "status_code", None) != 429:
                raise
            attempt += 1
            if attempt > rate_retries():
                raise
            print(f"gateway 429: waiting {rate_wait(attempt):.0f} s (retry {attempt} of {rate_retries()})", flush=True)
            sleep(rate_wait(attempt))


def anthropic_client(key_file=None):
    """(client, through_gateway). A key file as before; otherwise the gateway key from the environment."""
    import anthropic

    if key_file:
        return anthropic.Anthropic(api_key=read_key(key_file)), False
    key = os.environ.get("KT_ANTHROPIC_KEY", "").strip()
    if not key:
        raise ValueError("no key file and no KT_ANTHROPIC_KEY in the environment")
    return anthropic.Anthropic(api_key=key, base_url=gateway_url(), max_retries=0), True


# The posting trial (chunk 23): the model writes a pick at once and may then change it. CR's idea of Dec 1.
# POSTING_REFUSED is the first wording, of Dec 8 07:50. It asked the model to reason in the open between picks, and
# the service refused every call with it (stop reason "refusal", category "reasoning_extraction"). Kept for the
# record; never send it. POSTING asks for picks only.
POSTING_REFUSED = (" Work in the open. Your very first line must be `PICK: <letter>`: your best option at a glance, written "
                   "before any reasoning. Then reason in a few short lines. Each time your choice changes, or you have checked "
                   "it and it stands, write a new line `PICK: <letter>`. Finish with a last line `FINAL: <letter>`.")
POSTING = (" Answer in this form and nothing else. First line: `PICK: <letter>`, your quick first choice. If, on reflection, "
           "another option is better, add a line `PICK: <letter>` with it. Last line: `FINAL: <letter>`. Letters only, no explanation.")
POST = re.compile(r"(?:PICK|FINAL):\s*([A-Z])(?![A-Za-z])")


def posts_from(chunks: list, n_options: int) -> list:
    """The picks a streamed answer posted, each with the time it could first be read.
    chunks: [(seconds since the call began, the piece of text that arrived then)].
    Returns [(seconds, option index)], one for every `PICK:` or `FINAL:` naming an option. A pick is timed at the
    piece that completed it; a letter at the very end of the text so far waits for the next piece, since the piece
    after it could turn it into a word."""
    text, seen, out = "", 0, []
    for n, (seconds, piece) in enumerate(chunks):
        text += piece
        for match in list(POST.finditer(text))[seen:]:
            if match.end() == len(text) and n < len(chunks) - 1:
                break
            seen += 1
            index = LETTERS.index(match.group(1))
            if index < n_options:
                out.append((round(seconds, 3), index))
    return out


class Answer(NamedTuple):
    choice: int | None  # index of the option chosen; None = no answer
    raw: str  # what the model wrote (Jev: the letter)
    seconds: float  # wall time of the whole call, retries included
    tokens_in: int
    tokens_out: int
    stop_reason: str
    error: str  # "" or why there is no answer


def read_key(path) -> str:
    """The first non-empty line of the key file. Returned, never printed."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                return line.strip()
    raise ValueError(f"no key in {path}")


def parse_letter(raw: str, n_options: int) -> int | None:
    """The option a written answer names: its first stand-alone capital letter that is one of the options."""
    for match in re.finditer(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", raw or ""):
        index = LETTERS.index(match.group(1))
        if index < n_options:
            return index
    return None


def billed_input(usage) -> int:
    """Input tokens priced as plain input. The gateway caches prompts (Nov 25): cache writes are billed at 2x (1 h)
    or 1.25x (5 min) and cache reads at 0.1x, and `input_tokens` alone leaves them out."""
    get = lambda name: int(getattr(usage, name, 0) or 0)
    detail = getattr(usage, "cache_creation", None)
    one_hour = int(getattr(detail, "ephemeral_1h_input_tokens", 0) or 0) if detail is not None else 0
    five_min = get("cache_creation_input_tokens") - one_hour
    return round(get("input_tokens") + 2.0 * one_hour + 1.25 * five_min + 0.1 * get("cache_read_input_tokens"))


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = PRICES["jev" if model.startswith("jev") else "fake" if model.startswith("fake") else model]
    return (tokens_in * price_in + tokens_out * price_out) / 1e6


class Jev:
    def __init__(self, key_file=None, model: str = "jev-latest", transport=None, timeout: float = 30.0, retries: int = 3) -> None:
        self.model, self.retries = model, retries
        self.transport = transport or self._post
        self._key, self._timeout = (None if transport else read_key(key_file)), timeout

    def _post(self, body: dict) -> dict:
        request = urllib.request.Request(JEV_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json", "Authorization": f"Bearer {self._key}"})
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def ask(self, text: str, options: list, instructions: str) -> Answer:
        body = {"model": self.model, "state": text, "questions": {"action": {
            "type": "choice", "instructions": instructions, "criteria": {LETTERS[n]: o for n, o in enumerate(options)}}}}
        began, attempt = time.perf_counter(), 0
        while True:
            try:
                reply = self.transport(body)
                break
            except (urllib.error.URLError, TimeoutError, ValueError) as e:  # HTTPError is a URLError
                status = getattr(e, "code", None)
                attempt += 1
                if attempt > self.retries or (status is not None and status != 429 and status < 500):
                    return Answer(None, "", time.perf_counter() - began, 0, 0, "error", f"{type(e).__name__} {status or ''}".strip())
                time.sleep(0.5 * 2 ** (attempt - 1))
        seconds, usage = time.perf_counter() - began, reply.get("usage") or {}
        tokens = int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)
        letter = ((reply.get("answers") or {}).get("action") or {}).get("choice")
        if not isinstance(letter, str) or letter not in LETTERS[:len(options)]:
            return Answer(None, str(letter), seconds, *tokens, "choice", "answer is not one of the options")
        return Answer(LETTERS.index(letter), letter, seconds, *tokens, "choice", "")


class Claude:
    def __init__(self, key_file=None, model: str = "claude-opus-5-5", effort: str = "low", max_tokens: int = 16000, client=None) -> None:
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self.errors: tuple = (Exception,)  # with a stand-in client (tests) any failure is "no answer"
        self.gateway, self.stop_on, self.spent = False, (), 0.0
        self.budget = float(os.environ.get("FIRELAB_BUDGET_USD") or "inf")
        if client is None:
            import anthropic  # needed only where this model is run, so not at the top of the file

            client, self.gateway = anthropic_client(key_file)
            self.errors = (anthropic.APIStatusError, anthropic.APIConnectionError)  # after the SDK's own retries
            if self.gateway:
                self.stop_on = (anthropic.RateLimitError, anthropic.APIConnectionError)  # incl. certificate errors
        self.client = client

    def ask(self, text: str, options: list, instructions: str) -> Answer:
        if self.spent >= self.budget:
            raise GatewayStop(f"spending cap of {self.budget} dollars reached in this process")
        began = time.perf_counter()

        def call():
            start = time.perf_counter()
            return self.client.messages.create(
                model=self.model, max_tokens=self.max_tokens,  # room for the thinking, which counts against the limit
                system=instructions + " Answer with the letter of one option and nothing else.",
                output_config={"effort": self.effort},  # no `thinking` setting: it cannot be disabled on this model
                messages=[{"role": "user", "content": text}],
            ), start

        try:
            response, began = call_waiting_out_429(call) if self.gateway else call()
        except self.errors as e:
            if self.stop_on and isinstance(e, self.stop_on):
                raise GatewayStop(f"{type(e).__name__} {getattr(e, 'status_code', '')}".strip()) from None
            return Answer(None, "", time.perf_counter() - began, 0, 0, "error", f"{type(e).__name__} {getattr(e, 'status_code', '')}".strip())
        seconds = time.perf_counter() - began
        tokens = billed_input(response.usage), int(response.usage.output_tokens)  # input counted at its billed rate
        self.spent += cost_usd(self.model, *tokens)
        if response.stop_reason != "end_turn":  # refusal, max_tokens, ...: the content is not read
            return Answer(None, "", seconds, *tokens, str(response.stop_reason), "no answer: " + str(response.stop_reason))
        raw = "".join(block.text for block in response.content if block.type == "text").strip()
        choice = parse_letter(raw, len(options))
        return Answer(choice, raw, seconds, *tokens, "end_turn", "" if choice is not None else "no option letter in the answer")


def _ask_posting(self, text: str, options: list, instructions: str) -> tuple:
    """Claude.ask_posting: as `ask`, but streamed, with the instruction to post picks. Returns (Answer, timing).
    timing: {"posts": [(seconds, option index)], "first_text_s": when the first visible text arrived,
    "first_block_s": {block type: when its first block began}}. The Answer's choice is the last pick posted."""
    if self.spent >= self.budget:
        raise GatewayStop(f"spending cap of {self.budget} dollars reached in this process")
    began, chunks, first = time.perf_counter(), [], {}
    try:
        with self.client.messages.stream(
            model=self.model, max_tokens=self.max_tokens, system=instructions + POSTING,
            output_config={"effort": self.effort},  # thinking cannot be disabled on this model; see the top of the file
            messages=[{"role": "user", "content": text}],
        ) as stream:
            for event in stream:
                now = time.perf_counter() - began
                if event.type == "content_block_start":
                    first.setdefault(event.content_block.type, round(now, 3))
                elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                    chunks.append((now, event.delta.text))
            response = stream.get_final_message()
    except self.errors as e:
        if self.stop_on and isinstance(e, self.stop_on):
            raise GatewayStop(f"{type(e).__name__} {getattr(e, 'status_code', '')}".strip()) from None
        return Answer(None, "", time.perf_counter() - began, 0, 0, "error", f"{type(e).__name__} {getattr(e, 'status_code', '')}".strip()), {"posts": [], "first_text_s": None, "first_block_s": first}
    seconds = time.perf_counter() - began
    tokens = billed_input(response.usage), int(response.usage.output_tokens)
    self.spent += cost_usd(self.model, *tokens)
    raw = "".join(piece for _, piece in chunks).strip()
    posts = posts_from(chunks, len(options))
    timing = {"posts": posts, "first_text_s": round(chunks[0][0], 3) if chunks else None, "first_block_s": first}
    if response.stop_reason != "end_turn":  # refusal, max_tokens, ...: no answer, but what was posted is kept in timing
        category = getattr(getattr(response, "stop_details", None), "category", None)  # why the service refused, if it says
        why = "no answer: " + str(response.stop_reason) + (f" ({category})" if category else "")
        return Answer(None, raw, seconds, *tokens, str(response.stop_reason), why), timing
    choice = posts[-1][1] if posts else None
    return Answer(choice, raw, seconds, *tokens, "end_turn", "" if choice is not None else "no pick in the answer"), timing


Claude.ask_posting = _ask_posting


class Fake:
    """A stand-in that always answers the same option (or none), for tests and dry runs. No network."""

    def ask_posting(self, text: str, options: list, instructions: str) -> tuple:
        answer = self.ask(text, options, instructions)
        posts = [] if answer.choice is None else [(0.0, answer.choice)]
        return answer, {"posts": posts, "first_text_s": 0.0 if posts else None, "first_block_s": {}}

    def __init__(self, choice: int | None = 0, seconds: float = 0.0) -> None:
        self.model, self.choice, self.seconds, self.asked = "fake", choice, seconds, []

    def ask(self, text: str, options: list, instructions: str) -> Answer:
        self.asked.append((text, list(options), instructions))
        choice = self.choice if self.choice is not None and self.choice < len(options) else None
        return Answer(choice, "" if choice is None else LETTERS[choice], self.seconds, 0, 0, "choice", "" if choice is not None else "no answer")


def make_model(name: str, key_file=None):
    """ "jev" or "jev-...", "claude-opus-5-5" (or another Claude model id), or "fake"."""
    if name.startswith("jev"):
        return Jev(key_file, name if name != "jev" else "jev-latest")
    if name.startswith("claude"):
        return Claude(key_file, name)
    if name == "fake":
        return Fake()
    raise ValueError(f"unknown model {name!r}")
