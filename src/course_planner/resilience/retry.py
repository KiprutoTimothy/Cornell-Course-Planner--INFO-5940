"""Retry with exponential backoff and optional per-attempt timeout (LC-2)."""

import asyncio
from collections.abc import Awaitable, Callable

import tenacity


def retry_policy(
    attempts: int = 3,
    backoff_seconds: float = 1.0,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
) -> tenacity.AsyncRetrying:
    """Build a tenacity policy that reraises the last error after ``attempts`` tries."""
    return tenacity.AsyncRetrying(
        stop=tenacity.stop_after_attempt(attempts),
        wait=tenacity.wait_exponential(multiplier=backoff_seconds, max=8),
        retry=tenacity.retry_if_exception_type(retry_on),
        reraise=True,
    )


async def run_with_retry[T](
    fn: Callable[[], Awaitable[T]],
    attempts: int = 3,
    backoff_seconds: float = 1.0,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    timeout_seconds: float | None = None,
) -> T:
    """Call ``fn`` with retries; each attempt is bounded by ``timeout_seconds`` if given.

    A per-attempt ``TimeoutError`` is retried when it matches ``retry_on``.
    """

    async def attempt() -> T:
        if timeout_seconds is None:
            return await fn()
        return await asyncio.wait_for(fn(), timeout_seconds)

    return await retry_policy(attempts, backoff_seconds, retry_on)(attempt)
