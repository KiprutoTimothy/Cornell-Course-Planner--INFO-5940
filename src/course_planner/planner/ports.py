"""What U3 needs from other units, as structural types (ports).

U3 reaches U1 (`CatalogStore`) only through `CatalogReader`, and U2's chain builder only
through `ChainBuilder`. The real implementations satisfy these Protocols without inheriting
from them (U3 code generation plan, Question 1:A).
"""

from collections.abc import Callable
from typing import Protocol

from course_planner.prereq import RuleKind, StoredRule


class CourseInfo(Protocol):
    """The course fields U3 reads (U1 `Course`)."""

    @property
    def code(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def credits_min(self) -> int: ...
    @property
    def credits_max(self) -> int: ...
    @property
    def roster_url(self) -> str: ...


class CatalogReader(Protocol):
    """Read-only catalog access (U1 `CatalogStore`, C5)."""

    def has_course(self, code: str) -> bool: ...

    def get_course(self, code: str) -> CourseInfo | None: ...

    def offering_terms(self, code: str) -> list[str]:
        """Terms the course was offered in the loaded history, for example ["FA23", "SP25"]."""
        ...

    def get_rule(self, code: str, kind: RuleKind) -> StoredRule | None: ...

    def forbidden_overlaps(self, code: str) -> frozenset[str]: ...

    def similarity(self, text: str, code: str) -> float:
        """Cosine similarity between `text` and the course's title and description (F3:A).

        New interface requested from U1 (Addis).
        """
        ...

    def latest_term(self) -> str:
        """Most recent term in the loaded snapshot (BR-OFF-2). New interface requested from U1."""
        ...


class SearchHit(Protocol):
    """The search-hit field U3 reads (U1 `SearchHit`, C7)."""

    @property
    def code(self) -> str: ...


ChainBuilder = Callable[[str, frozenset[str]], frozenset[str]]
"""(target course, taken courses) -> courses in the prerequisite chain that are not taken.

Wired to U2's `build_chain` by U4 (an adapter that returns the chain's missing courses).
"""
