"""Tests for the sliding-window rate limiter."""

import pytest

from app.errors import RateLimitError
from app.rate_limit import WINDOW_SECONDS, RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_blocks_the_request_after_the_limit():
    limiter = RateLimiter(clock=FakeClock())
    for _ in range(10):
        limiter.check("1.1.1.1", "upload", 10)
    with pytest.raises(RateLimitError):
        limiter.check("1.1.1.1", "upload", 10)


def test_window_resets_after_an_hour():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    for _ in range(10):
        limiter.check("1.1.1.1", "upload", 10)
    clock.now += WINDOW_SECONDS
    limiter.check("1.1.1.1", "upload", 10)  # allowed again


def test_ips_and_groups_are_counted_separately():
    limiter = RateLimiter(clock=FakeClock())
    limiter.check("1.1.1.1", "upload", 1)
    limiter.check("2.2.2.2", "upload", 1)  # different IP
    limiter.check("1.1.1.1", "ask", 1)  # different group
    with pytest.raises(RateLimitError):
        limiter.check("1.1.1.1", "upload", 1)
