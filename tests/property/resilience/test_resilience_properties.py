"""Properties P-RES-1 (breaker), P-RES-2 (retry), P-RES-3 (LRU cache)."""

import asyncio

from hypothesis import given
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from course_planner.resilience import BreakerState, CircuitBreaker, LruCache, run_with_retry

THRESHOLD = 3
RESET = 10.0


class BreakerMachine(RuleBasedStateMachine):
    """P-RES-1: breaker state matches a simple model under any event sequence."""

    def __init__(self) -> None:
        super().__init__()
        self.now = 0.0
        self.breaker = CircuitBreaker(THRESHOLD, RESET, clock=lambda: self.now)
        self.failures = 0
        self.opened_at: float | None = None

    def model_state(self) -> BreakerState:
        if self.opened_at is None:
            return BreakerState.CLOSED
        if self.now - self.opened_at >= RESET:
            return BreakerState.HALF_OPEN
        return BreakerState.OPEN

    @rule()
    def success(self) -> None:
        self.breaker.record_success()
        self.failures = 0
        self.opened_at = None

    @rule()
    def failure(self) -> None:
        state = self.model_state()
        self.breaker.record_failure()
        self.failures += 1
        if state is BreakerState.HALF_OPEN or (
            state is BreakerState.CLOSED and self.failures >= THRESHOLD
        ):
            self.opened_at = self.now

    @rule(dt=st.floats(min_value=0, max_value=20))
    def advance(self, dt: float) -> None:
        self.now += dt

    @invariant()
    def matches_model(self) -> None:
        assert self.breaker.state is self.model_state()
        assert self.breaker.allow() == (self.model_state() is not BreakerState.OPEN)


TestBreakerMachine = BreakerMachine.TestCase


@given(attempts=st.integers(1, 5), failures=st.integers(0, 8))
def test_retry_calls_min_failures_plus_one_and_attempts(attempts: int, failures: int) -> None:
    calls = 0

    async def fn() -> int:
        nonlocal calls
        calls += 1
        if calls <= failures:
            raise RuntimeError(calls)
        return calls

    async def run() -> int:
        return await run_with_retry(fn, attempts=attempts, backoff_seconds=0)

    if failures < attempts:
        assert asyncio.run(run()) == failures + 1
    else:
        try:
            asyncio.run(run())
        except RuntimeError as exc:
            assert exc.args == (attempts,)
        else:
            raise AssertionError("expected RuntimeError")
    assert calls == min(failures + 1, attempts)


@given(
    capacity=st.integers(1, 5),
    ops=st.lists(st.tuples(st.booleans(), st.integers(0, 8)), max_size=40),
)
def test_lru_cache_bounded_and_keeps_most_recent_key(
    capacity: int, ops: list[tuple[bool, int]]
) -> None:
    cache: LruCache[int, int] = LruCache(capacity)
    last_present: int | None = None
    for is_put, key in ops:
        if is_put:
            cache.put(key, key * 10)
            last_present = key
        elif cache.get(key) is not None:
            last_present = key
        assert len(cache) <= capacity
        if last_present is not None:
            assert cache.get(last_present) == last_present * 10
