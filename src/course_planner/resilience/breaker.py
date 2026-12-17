"""Circuit breaker (LC-1)."""

import time
from collections.abc import Awaitable, Callable
from enum import StrEnum


class BreakerState(StrEnum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Raised when a call is rejected because the circuit is open."""


class CircuitBreaker:
    """Opens after consecutive failures; half-opens after a cool-down.

    Args:
        failure_threshold: Consecutive failures that open the circuit.
        reset_seconds: Seconds after opening before a trial call is allowed.
        clock: Monotonic time source (injectable for tests).
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> BreakerState:
        """Current state; OPEN becomes HALF_OPEN once the reset time has elapsed."""
        if self._opened_at is None:
            return BreakerState.CLOSED
        if self._clock() - self._opened_at >= self._reset_seconds:
            return BreakerState.HALF_OPEN
        return BreakerState.OPEN

    def allow(self) -> bool:
        """Return False only while the circuit is OPEN."""
        return self.state is not BreakerState.OPEN

    def record_success(self) -> None:
        """Close the circuit and reset the failure count."""
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        """Count a failure; open (or re-open from HALF_OPEN) when warranted."""
        state = self.state
        self._failures += 1
        # A failure while already OPEN must not restart the timer.
        if state is BreakerState.HALF_OPEN or (
            state is BreakerState.CLOSED and self._failures >= self._threshold
        ):
            self._opened_at = self._clock()

    async def call[T](self, fn: Callable[[], Awaitable[T]]) -> T:
        """Run ``fn`` through the breaker.

        Raises:
            CircuitOpenError: If the circuit is open.
            Exception: Whatever ``fn`` raises (recorded as a failure).
        """
        if not self.allow():
            raise CircuitOpenError("circuit is open")
        try:
            result = await fn()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result
