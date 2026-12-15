"""All calls to the LLM (Groq) go through here.

Services depend on anything with a `complete(system, user, json_mode)` method, so tests
pass `FakeLLM` from tests/fakes.py and never call Groq or need an API key.
"""

import logging

from app import config
from app.errors import LLMUnavailableError

logger = logging.getLogger(__name__)

BUSY = "The answer service is busy right now. Please try again in a minute."
NO_KEY = "The answer service isn't set up yet: the server has no GROQ_API_KEY."


class GroqLLM:
    """Groq chat completions with retries. The client is made on first use."""

    def __init__(self, api_key: str = config.GROQ_API_KEY, model: str = config.GROQ_MODEL) -> None:
        self._api_key = api_key
        self.model = model
        self._client = None

    def _get_client(self):
        if not self._api_key:
            # Only complain when an answer is actually needed: the app (and every
            # test) starts fine without a key.
            raise LLMUnavailableError(NO_KEY)
        if self._client is None:
            from groq import Groq

            # The groq client itself retries rate limits and server errors, waiting
            # longer before each new try.
            self._client = Groq(
                api_key=self._api_key,
                max_retries=config.LLM_MAX_RETRIES,
                timeout=config.LLM_TIMEOUT_SECONDS,
            )
        return self._client

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        """Send one system + user message and return the reply text."""
        import groq

        client = self._get_client()
        extra = {}
        if json_mode:
            extra["response_format"] = {"type": "json_object"}
            extra["max_completion_tokens"] = config.JSON_MAX_TOKENS
            if self.model.startswith("openai/gpt-oss"):
                # See config.JSON_REASONING_EFFORT: otherwise the reply can come back empty.
                extra["reasoning_effort"] = config.JSON_REASONING_EFFORT
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=0.2,  # low: we want faithful answers, not creative ones
                **extra,
            )
        except groq.APIError:
            # Still failing after the retries. Log the details, show a short message.
            logger.exception("Groq call failed")
            raise LLMUnavailableError(BUSY) from None
        return response.choices[0].message.content or ""
