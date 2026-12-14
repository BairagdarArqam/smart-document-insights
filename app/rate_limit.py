"""Per-IP rate limits, kept in memory.

Sliding window: we remember the time of each recent request per (IP, group) and
refuse a new one if there are already `max_requests` in the last hour.

Limits reset when the server restarts, and each Cloud Run instance counts on its own.
That is good enough to stop one person from using up our Groq quota.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request

from app.errors import RateLimitError

WINDOW_SECONDS = 3600


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        # The clock is a parameter so tests can move time forward without sleeping.
        self._clock = clock
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, ip: str, group: str, max_requests: int) -> None:
        """Record one request, or raise RateLimitError if the limit is reached."""
        now = self._clock()
        with self._lock:
            hits = self._hits[(ip, group)]
            # Forget requests that are older than the window.
            while hits and hits[0] <= now - WINDOW_SECONDS:
                hits.popleft()
            if len(hits) >= max_requests:
                raise RateLimitError(
                    "Too many requests. Please wait a while and try again."
                )
            hits.append(now)


# One shared limiter for the whole app.
limiter = RateLimiter()


def limit(group: str, max_requests: int) -> Callable[[Request], None]:
    """Make a FastAPI dependency, e.g. `Depends(limit("ask", config.RATE_LIMIT_ASK))`."""

    def dependency(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        limiter.check(ip, group, max_requests)

    return dependency
