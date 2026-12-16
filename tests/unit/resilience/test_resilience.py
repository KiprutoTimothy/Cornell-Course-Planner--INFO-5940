"""Unit tests for the shared resilience primitives."""

import asyncio
import time

import pytest

from course_planner.resilience import (
    BreakerState,
    CircuitBreaker,
    CircuitOpenError,
    ConcurrencyLimit,
    LruCache,
    SessionCache,
    run_with_retry,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_breaker() -> tuple[CircuitBreaker, FakeClock]:
    clock = FakeClock()
    return CircuitBreaker(failure_threshold=3, reset_seconds=30.0, clock=clock), clock


def trip(breaker: CircuitBreaker) -> None:
    for _ in range(3):
        breaker.record_failure()


def test_breaker_opens_after_three_failures() -> None:
    breaker, _ = make_breaker()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state is BreakerState.CLOSED
    breaker.record_failure()
    assert breaker.state is BreakerState.OPEN
    assert not breaker.allow()


def test_breaker_half_opens_after_reset() -> None:
    breaker, clock = make_breaker()
    trip(breaker)
    clock.now = 29.9
    assert breaker.state is BreakerState.OPEN
    clock.now = 30.0
    assert breaker.state is BreakerState.HALF_OPEN
    assert breaker.allow()


def test_breaker_closes_on_success_from_half_open() -> None:
    breaker, clock = make_breaker()
    trip(breaker)
    clock.now = 30.0
    breaker.record_success()
    assert breaker.state is BreakerState.CLOSED
    breaker.record_failure()
    assert breaker.state is BreakerState.CLOSED


def test_breaker_reopens_on_half_open_failure_and_restarts_timer() -> None:
    breaker, clock = make_breaker()
    trip(breaker)
    clock.now = 30.0
    breaker.record_failure()
    assert breaker.state is BreakerState.OPEN
    clock.now = 59.9
    assert breaker.state is BreakerState.OPEN
    clock.now = 60.0
    assert breaker.state is BreakerState.HALF_OPEN


def test_breaker_call_raises_circuit_open_error_when_open() -> None:
    breaker, _ = make_breaker()
    trip(breaker)
    calls = 0

    async def fn() -> int:
        nonlocal calls
        calls += 1
        return 1

    with pytest.raises(CircuitOpenError):
        asyncio.run(breaker.call(fn))
    assert calls == 0


def test_breaker_call_records_failure_and_success() -> None:
    breaker, _ = make_breaker()

    async def boom() -> int:
        raise ValueError("x")

    async def ok() -> int:
        return 7

    for _ in range(3):
        with pytest.raises(ValueError, match="x"):
            asyncio.run(breaker.call(boom))
    assert breaker.state is BreakerState.OPEN
    breaker.record_success()
    assert asyncio.run(breaker.call(ok)) == 7


class Flaky:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    async def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError(f"fail {self.calls}")
        return "ok"


def test_retry_calls_exactly_n_times_then_reraises() -> None:
    fn = Flaky(failures=10)
    with pytest.raises(RuntimeError, match="fail 3"):
        asyncio.run(run_with_retry(fn, attempts=3, backoff_seconds=0))
    assert fn.calls == 3


def test_retry_returns_first_success() -> None:
    fn = Flaky(failures=0)
    assert asyncio.run(run_with_retry(fn, attempts=3, backoff_seconds=0)) == "ok"
    assert fn.calls == 1


def test_retry_does_not_retry_unlisted_exception() -> None:
    fn = Flaky(failures=10)
    with pytest.raises(RuntimeError):
        asyncio.run(run_with_retry(fn, attempts=3, backoff_seconds=0, retry_on=(ValueError,)))
    assert fn.calls == 1


def test_retry_timeout_counts_as_failed_attempt() -> None:
    calls = 0

    async def slow() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            await asyncio.sleep(1)
        return "done"

    result = asyncio.run(
        run_with_retry(
            slow, attempts=3, backoff_seconds=0, retry_on=(TimeoutError,), timeout_seconds=0.01
        )
    )
    assert result == "done"
    assert calls == 3


def test_retry_timeout_reraises_when_attempts_exhausted() -> None:
    async def slow() -> str:
        await asyncio.sleep(1)
        return "never"

    with pytest.raises(TimeoutError):
        asyncio.run(
            run_with_retry(
                slow, attempts=2, backoff_seconds=0, retry_on=(TimeoutError,), timeout_seconds=0.01
            )
        )


def test_concurrency_limit_raises_timeout_past_deadline() -> None:
    limit = ConcurrencyLimit(1)

    async def scenario() -> None:
        async with limit.slot(), limit.slot(deadline=time.monotonic() + 0.02):
            pass

    with pytest.raises(TimeoutError):
        asyncio.run(scenario())
    assert limit.in_use == 0


def test_concurrency_limit_never_exceeds_limit() -> None:
    limit = ConcurrencyLimit(2)
    peak = 0

    async def worker() -> None:
        nonlocal peak
        async with limit.slot():
            peak = max(peak, limit.in_use)
            await asyncio.sleep(0.005)

    async def scenario() -> None:
        await asyncio.gather(*(worker() for _ in range(8)))

    asyncio.run(scenario())
    assert peak == 2
    assert limit.in_use == 0


def test_lru_cache_evicts_least_recently_used() -> None:
    cache: LruCache[str, int] = LruCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1
    cache.put("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    assert len(cache) == 2


def test_lru_cache_clear_empties() -> None:
    cache: LruCache[str, int] = LruCache(2)
    cache.put("a", 1)
    cache.clear()
    assert len(cache) == 0
    assert cache.get("a") is None


def test_session_cache_isolates_sessions() -> None:
    cache: SessionCache[int] = SessionCache()
    cache.put("s1", "k", 1)
    cache.put("s2", "k", 2)
    assert cache.get("s1", "k") == 1
    cache.clear_session("s1")
    assert cache.get("s1", "k") is None
    assert cache.get("s2", "k") == 2
    cache.clear()
    assert cache.get("s2", "k") is None
