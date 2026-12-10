"""Unit tests for the rate limiter and the Origin check."""

from app.core.origin_check import origin_allowed
from app.core.rate_limit import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limiter_allows_up_to_limit_then_blocks() -> None:
    clock = FakeClock()
    limiter = RateLimiter(3, 60, clock)

    for _ in range(3):
        assert limiter.retry_after("k") is None
        limiter.record("k")

    assert limiter.retry_after("k") == 60


def test_limiter_window_slides() -> None:
    clock = FakeClock()
    limiter = RateLimiter(2, 60, clock)
    limiter.record("k")
    clock.now += 30
    limiter.record("k")

    clock.now += 20
    assert limiter.retry_after("k") == 10  # oldest hit leaves the window in 10s
    clock.now += 10
    assert limiter.retry_after("k") is None


def test_limiter_keys_are_independent_and_resettable() -> None:
    limiter = RateLimiter(1, 60, FakeClock())
    limiter.record("a")

    assert limiter.retry_after("a") is not None
    assert limiter.retry_after("b") is None
    limiter.reset("a")
    assert limiter.retry_after("a") is None


def test_origin_allowed() -> None:
    allowed = ["http://localhost:5173"]

    assert origin_allowed("http://localhost:5173", "localhost:8000", allowed)
    assert origin_allowed("http://localhost:8000", "localhost:8000", allowed)  # same origin
    assert not origin_allowed("https://evil.example", "localhost:8000", allowed)
    assert not origin_allowed("null", "localhost:8000", allowed)
