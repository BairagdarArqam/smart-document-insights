"""Groq for the evaluation scripts: replies cached on disk, calls paced for the free tier.

The free tier allows about 100 requests a day and 8,000 tokens a minute per model. The
cache means a rerun (or a run that stopped at the daily limit) never pays twice for the
same prompt, and the pacing keeps each model under its per-minute token limit.
"""

import hashlib
import json
import time
from collections import deque
from pathlib import Path

from app.errors import LLMUnavailableError
from app.services.llm import GroqLLM
from app.services.overview import estimate_tokens

TOKENS_PER_MINUTE = 7000  # a little under Groq's 8,000, to leave room for estimate errors
REPLY_TOKENS = 1500  # what we assume a reply uses, since we can't know it in advance


class CachingLLM:
    def __init__(self, cache_file: Path, model: str | None = None,
                 offline: bool = False) -> None:
        self._llm = GroqLLM(model=model) if model else GroqLLM()
        self.model = self._llm.model
        self._file = cache_file
        self._cache: dict[str, str] = (json.loads(cache_file.read_text(encoding="utf-8"))
                                       if cache_file.exists() else {})
        self._recent: deque[tuple[float, int]] = deque()  # (time, tokens) of recent calls
        self.calls = 0  # real Groq calls this run
        self.requests = 0  # replies asked for, cached or not: what an Overview costs
        self.failures = 0
        # Seconds spent this run, kept apart because they mean different things:
        # waiting is our own pacing for the per-minute token limit (not what a user of the
        # app sees); a call is the Groq request itself, including the groq client's own
        # retries after a rate-limit reply.
        self.wait_seconds = 0.0
        self.call_seconds = 0.0
        # Offline: cached replies only. A prompt not in the cache fails like a busy Groq,
        # so a rerun that only re-scores old replies never spends the daily quota.
        self.offline = offline

    def _wait_for_budget(self, tokens: int) -> None:
        started = time.perf_counter()
        try:
            self._sleep_until_budget(tokens)
        finally:
            self.wait_seconds += time.perf_counter() - started

    def _sleep_until_budget(self, tokens: int) -> None:
        while True:
            now = time.monotonic()
            while self._recent and self._recent[0][0] < now - 60:
                self._recent.popleft()
            if sum(t for _, t in self._recent) + tokens <= TOKENS_PER_MINUTE or not self._recent:
                return
            time.sleep(max(1.0, self._recent[0][0] + 60 - now))

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        self.requests += 1
        key = hashlib.sha256(f"{self.model}\n{system}\n{user}\n{json_mode}".encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]
        if self.offline:
            self.failures += 1
            raise LLMUnavailableError("Not in the cache (offline run).")
        tokens = estimate_tokens(system + user) + REPLY_TOKENS
        self._wait_for_budget(tokens)
        self._recent.append((time.monotonic(), tokens))
        started = time.perf_counter()
        try:
            reply = self._llm.complete(system, user, json_mode)
        except LLMUnavailableError:
            self.failures += 1
            raise
        finally:
            self.call_seconds += time.perf_counter() - started
        self.calls += 1
        self._cache[key] = reply
        self._file.parent.mkdir(exist_ok=True)
        self._file.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0),
                              encoding="utf-8")
        return reply
