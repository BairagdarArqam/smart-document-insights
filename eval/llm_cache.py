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
    def __init__(self, cache_file: Path, model: str | None = None) -> None:
        self._llm = GroqLLM(model=model) if model else GroqLLM()
        self.model = self._llm.model
        self._file = cache_file
        self._cache: dict[str, str] = (json.loads(cache_file.read_text(encoding="utf-8"))
                                       if cache_file.exists() else {})
        self._recent: deque[tuple[float, int]] = deque()  # (time, tokens) of recent calls
        self.calls = 0  # real Groq calls this run
        self.failures = 0

    def _wait_for_budget(self, tokens: int) -> None:
        while True:
            now = time.monotonic()
            while self._recent and self._recent[0][0] < now - 60:
                self._recent.popleft()
            if sum(t for _, t in self._recent) + tokens <= TOKENS_PER_MINUTE or not self._recent:
                return
            time.sleep(max(1.0, self._recent[0][0] + 60 - now))

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        key = hashlib.sha256(f"{self.model}\n{system}\n{user}\n{json_mode}".encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]
        tokens = estimate_tokens(system + user) + REPLY_TOKENS
        self._wait_for_budget(tokens)
        self._recent.append((time.monotonic(), tokens))
        try:
            reply = self._llm.complete(system, user, json_mode)
        except LLMUnavailableError:
            self.failures += 1
            raise
        self.calls += 1
        self._cache[key] = reply
        self._file.parent.mkdir(exist_ok=True)
        self._file.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0),
                              encoding="utf-8")
        return reply
