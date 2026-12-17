"""What U4 needs from U1 and U2, as structural types (functional design Q1:A, refinement R1).

U1 (`catalog`) and most of U2 (`prereq`) are not built yet. The real classes satisfy these
Protocols without inheriting from them, and are wired in when they land. Catalog reads reuse
U3's `CatalogReader`. Shapes follow component-methods.md C7, C8, C11, C13, C14.
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Literal, Protocol

from course_planner.planner import CatalogReader
from course_planner.prereq import Rule, StoredRule

__all__ = [
    "CatalogReader",
    "ChainPort",
    "ChecklistInfo",
    "ChecklistItemInfo",
    "ChecklistPort",
    "GroundingPort",
    "GroundingResultInfo",
    "ParseCheckInfo",
    "ParseCheckPort",
    "PrereqChainInfo",
    "SearchHitInfo",
    "SearchPort",
]


class SearchHitInfo(Protocol):
    """Fields of U1 `SearchHit` that U4 reads."""

    @property
    def code(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def credits_max(self) -> int: ...
    @property
    def roster_url(self) -> str: ...


class SearchPort(Protocol):
    """U1 `HybridSearch` (C7)."""

    def query(
        self, text: str, top_k: int, min_level: int, max_level: int
    ) -> Sequence[SearchHitInfo]: ...


class GroundingResultInfo(Protocol):
    """U1 `GroundingResult` (C8)."""

    @property
    def kept(self) -> Sequence[str]: ...
    @property
    def dropped(self) -> Sequence[str]: ...


class GroundingPort(Protocol):
    """U1 `GroundingCheck` (C8). Logs a fabrication event for every dropped code."""

    def filter_codes(self, codes: Iterable[str], source: str) -> GroundingResultInfo: ...


class PrereqChainInfo(Protocol):
    """The part of U2 `PrereqChain` (C13) that U4 reads: courses in the chain not yet taken."""

    @property
    def missing_courses(self) -> frozenset[str]: ...


class ChainPort(Protocol):
    """U2 `build_chain` (C13)."""

    def __call__(
        self,
        target: str,
        taken: frozenset[str],
        rule_for: Callable[[str], StoredRule | None],
    ) -> PrereqChainInfo: ...


class ChecklistItemInfo(Protocol):
    """U2 `ChecklistItem` (C14)."""

    @property
    def item_id(self) -> str: ...
    @property
    def kind(self) -> Literal["course", "clause"]: ...
    @property
    def label(self) -> str: ...
    @property
    def satisfied(self) -> bool: ...
    @property
    def outside_catalog(self) -> bool: ...


class ChecklistInfo(Protocol):
    """U2 `Checklist` (C14)."""

    @property
    def items(self) -> Sequence[ChecklistItemInfo]: ...


class ChecklistPort(Protocol):
    """U2 `build_checklist` (C14, CR-1)."""

    def __call__(
        self,
        stored: StoredRule,
        taken: frozenset[str],
        confirmed_clauses: frozenset[str],
        loaded_subjects: frozenset[str],
    ) -> ChecklistInfo: ...


class ParseCheckInfo(Protocol):
    """U2 `ParseCheckResult` (C11)."""

    @property
    def verified(self) -> bool: ...
    @property
    def failed_checks(self) -> tuple[str, ...]: ...


class ParseCheckPort(Protocol):
    """U2 `check_llm_parse` (C11)."""

    def __call__(
        self,
        text: str,
        first: Rule,
        second: Rule,
        known_subjects: frozenset[str],
        catalog_has: Callable[[str], bool],
    ) -> ParseCheckInfo: ...
