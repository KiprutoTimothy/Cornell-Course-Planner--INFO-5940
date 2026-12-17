"""HealthService (C27, BR-SVC-5): shallow and deep checks, startup embedding check.

U1's checks (SQLite, Chroma, embedding-model match) are passed in as callables, so U4 does
not import `catalog`.
"""

from collections.abc import Callable, Mapping

from course_planner.agent.gateway import LLMGateway
from course_planner.agent.services.models import DeepHealth
from course_planner.resilience import BreakerState


class EmbeddingMismatchError(RuntimeError):
    """The index was built with a different embedding model; run scripts/build_index.py."""


class HealthService:
    def __init__(
        self,
        gateway: LLMGateway,
        checks: Mapping[str, Callable[[], bool]],
        embedding_matches: Callable[[], bool],
    ) -> None:
        self._gateway = gateway
        self._checks = checks
        self._embedding_matches = embedding_matches

    def shallow(self) -> dict[str, str]:
        return {"status": "ok"}

    async def deep(self) -> DeepHealth:
        checks = {name: check() for name, check in self._checks.items()}
        if self._gateway.breaker.state is BreakerState.OPEN:
            return DeepHealth(model="circuit_open", checks=checks)
        if not self._gateway.warm:
            # A successful ping finishes warm-up (LC-6).
            return DeepHealth(
                model="ok" if await self._gateway.warm_up() else "warming_up", checks=checks
            )
        return DeepHealth(
            model="ok" if await self._gateway.ping() else "unreachable", checks=checks
        )

    def startup_check(self) -> None:
        if not self._embedding_matches():
            raise EmbeddingMismatchError(
                "The search index was built with a different embedding model. "
                "Run `uv run python scripts/build_index.py`."
            )
