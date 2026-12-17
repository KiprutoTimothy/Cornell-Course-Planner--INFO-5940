"""Concurrency limit with deadline-aware slot acquisition (LC-3)."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager


class ConcurrencyLimit:
    """Bounds concurrent work to ``limit`` slots.

    Args:
        limit: Maximum number of simultaneously held slots.
    """

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._semaphore = asyncio.Semaphore(limit)

    @property
    def in_use(self) -> int:
        """Number of slots currently held."""
        return self._limit - self._semaphore._value

    @asynccontextmanager
    async def slot(
        self,
        deadline: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> AsyncIterator[None]:
        """Hold a slot for the duration of the context.

        Args:
            deadline: Absolute time (per ``clock``) by which the slot must be acquired.
            clock: Time source for ``deadline``.

        Raises:
            TimeoutError: If the slot is not acquired before the deadline.
        """
        if deadline is None:
            await self._semaphore.acquire()
        else:
            await asyncio.wait_for(self._semaphore.acquire(), max(0.0, deadline - clock()))
        try:
            yield
        finally:
            self._semaphore.release()
