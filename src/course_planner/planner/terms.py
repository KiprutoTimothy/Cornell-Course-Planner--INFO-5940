"""C16 Offering and Credit Rules: horizon, offering terms, credits, overlaps.

Rules: BR-HOR, BR-OFF, BR-CRD-4, BR-OVL-1 in business-rules.md.
"""

from collections.abc import Callable, Iterable

from course_planner.planner.models import (
    HORIZON,
    OfferingStatus,
    PlannedCourse,
    StudentProfile,
    TermType,
    plan_terms,
    term_key,
    term_type,
)

__all__ = [
    "RECENT_WINDOW_TERMS",
    "extension_term",
    "offering_status",
    "overlaps",
    "placeable_terms",
    "plan_terms",
    "recent_window",
    "term_credits",
    "term_key",
    "term_type",
]

RECENT_WINDOW_TERMS = 4
"""Fall and spring terms in the recent-offering window: 2 years (BR-OFF-2)."""


def placeable_terms(profile: StudentProfile) -> list[str]:
    """Horizon terms that are not blocked (BR-HOR-3)."""
    return [t for t in plan_terms(profile.graduation_term) if t not in profile.unavailable_terms]


def extension_term(profile: StudentProfile) -> str | None:
    """First unblocked term after the horizon, up to FA28, for "add a semester" (BR-HOR-5)."""
    last = term_key(plan_terms(profile.graduation_term)[-1])
    for term in HORIZON:
        if term_key(term) > last and term not in profile.unavailable_terms:
            return term
    return None


def _previous_term(term: str) -> str:
    year = int(term[2:])
    return f"SP{year:02d}" if term.startswith("FA") else f"FA{year - 1:02d}"


def recent_window(latest_term: str) -> frozenset[str]:
    """The fall and spring terms of the 2 years ending at `latest_term` (BR-OFF-2)."""
    if not latest_term.startswith(("FA", "SP")):
        raise ValueError(f"not a fall or spring term: {latest_term}")
    window = [latest_term]
    while len(window) < RECENT_WINDOW_TERMS:
        window.append(_previous_term(window[-1]))
    return frozenset(window)


def _fall_spring(history: Iterable[str]) -> list[str]:
    return [t for t in history if t[:2] in ("FA", "SP") and t[2:].isdigit()]


def offering_status(code: str, term: str, history: list[str], latest_term: str) -> OfferingStatus:
    """Offering status of `code` placed in `term` (BR-OFF-3). `code` is kept for logging/tracing."""
    terms = _fall_spring(history)
    if not terms:
        return OfferingStatus(status="uncertain", reason="no_history")
    seen: frozenset[TermType] = frozenset(term_type(t) for t in terms)
    last = max(terms, key=term_key)
    wanted = term_type(term)
    if wanted not in seen:
        return OfferingStatus(status="wrong_term", term_types_seen=seen, last_offered=last)
    window = recent_window(latest_term)
    if not any(t in window and term_type(t) == wanted for t in terms):
        return OfferingStatus(
            status="uncertain", reason="not_recent", term_types_seen=seen, last_offered=last
        )
    return OfferingStatus(status="ok", term_types_seen=seen, last_offered=last)


def term_credits(courses: Iterable[PlannedCourse]) -> int:
    """Total credits of a term, pinned courses included (BR-CRD-4)."""
    return sum(course.credits for course in courses)


def overlaps(
    codes: Iterable[str],
    taken: frozenset[str],
    overlap_of: Callable[[str], frozenset[str]],
) -> list[tuple[str, str]]:
    """Forbidden-overlap pairs (a, b), a < b, among `codes` or between `codes` and `taken`.

    Two courses overlap if either lists the other (BR-OVL-1). Pairs are sorted.
    """
    planned = sorted(set(codes))
    pool = sorted(set(planned) | taken)
    pairs: set[tuple[str, str]] = set()
    for a in planned:
        for b in pool:
            if a == b or (a in taken and b in taken):
                continue
            if b in overlap_of(a) or a in overlap_of(b):
                pairs.add((min(a, b), max(a, b)))
    return sorted(pairs)
