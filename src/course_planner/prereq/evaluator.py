"""Deterministic prerequisite evaluator (C12) and rule model (C9).

Owner: U2 Prerequisite Engine (Carey). Seeded by U3 Code Generation from the approved
Example 2 in docs/technical-environment.md, unchanged (U3 code generation plan, Question 1:A).
"""

from enum import StrEnum
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, Field


class Status(StrEnum):
    MET = "Met"
    NOT_MET = "Not met"
    NEEDS_REVIEW = "Needs review"


class CourseReq(BaseModel):
    kind: Literal["course"] = "course"
    code: str


class ReviewFlag(BaseModel):
    """A clause code cannot decide, e.g. 'permission of instructor' or 'or equivalent'."""

    kind: Literal["review"] = "review"
    reason: str
    clause_id: str  # CR-1: the checklist item the student can confirm for this course


class AllOf(BaseModel):
    kind: Literal["all"] = "all"
    items: list["Rule"] = Field(min_length=1)


class AnyOf(BaseModel):
    kind: Literal["any"] = "any"
    items: list["Rule"] = Field(min_length=1)


Rule = Annotated[CourseReq | ReviewFlag | AllOf | AnyOf, Field(discriminator="kind")]
AllOf.model_rebuild()
AnyOf.model_rebuild()


class Verdict(BaseModel):
    status: Status
    missing: frozenset[str] = frozenset()
    reasons: tuple[str, ...] = ()
    original_text: str
    student_confirmed: bool = False  # CR-1: Met that relies on a confirmed clause


class _Result(NamedTuple):
    status: Status
    missing: frozenset[str] = frozenset()
    reasons: tuple[str, ...] = ()
    confirmed: bool = False  # Met only because of a student-confirmed clause


def evaluate(
    rule: Rule | None,
    taken: frozenset[str],
    original_text: str,
    verified: bool = True,
    confirmed_clauses: frozenset[str] = frozenset(),
) -> Verdict:
    """Evaluate a stored prerequisite rule against completed and earlier-planned courses.

    Args:
        rule: Parsed rule, or None when the course has no prerequisites.
        taken: Normalized codes of completed, in-progress, and earlier-term courses.
        original_text: Catalog prerequisite text, always returned for display.
        verified: False when the LLM parse failed the automated checks.
        confirmed_clauses: Clause IDs the student confirmed for this course only (FR-1.9.4).

    Returns:
        Verdict with status, missing courses, reasons, and the student-confirmed marker.
    """
    if not verified:
        return Verdict(
            status=Status.NEEDS_REVIEW,
            reasons=("unverified parse",),
            original_text=original_text,
        )
    if rule is None:
        return Verdict(status=Status.MET, original_text=original_text)
    result = _evaluate(rule, taken, confirmed_clauses)
    return Verdict(
        status=result.status,
        missing=result.missing,
        reasons=result.reasons,
        original_text=original_text,
        student_confirmed=result.confirmed,
    )


def _evaluate(rule: Rule, taken: frozenset[str], confirmed_clauses: frozenset[str]) -> _Result:
    if isinstance(rule, CourseReq):
        if rule.code in taken:
            return _Result(Status.MET)
        return _Result(Status.NOT_MET, frozenset({rule.code}))
    if isinstance(rule, ReviewFlag):
        if rule.clause_id in confirmed_clauses:
            return _Result(Status.MET, confirmed=True)
        return _Result(Status.NEEDS_REVIEW, reasons=(rule.reason,))

    results = [_evaluate(item, taken, confirmed_clauses) for item in rule.items]
    reasons = tuple(reason for result in results for reason in result.reasons)
    met = [result for result in results if result.status is Status.MET]

    if isinstance(rule, AllOf):
        not_met = [result.missing for result in results if result.status is Status.NOT_MET]
        if not_met:
            return _Result(Status.NOT_MET, frozenset().union(*not_met), reasons)
        if any(result.status is Status.NEEDS_REVIEW for result in results):
            return _Result(Status.NEEDS_REVIEW, reasons=reasons)
        return _Result(Status.MET, confirmed=any(result.confirmed for result in met))

    if met:
        # Prefer a branch the student met without relying on a confirmed clause.
        return _Result(Status.MET, confirmed=all(result.confirmed for result in met))
    if any(result.status is Status.NEEDS_REVIEW for result in results):
        return _Result(Status.NEEDS_REVIEW, reasons=reasons)
    cheapest = min((result.missing for result in results), key=lambda m: (len(m), sorted(m)))
    return _Result(Status.NOT_MET, cheapest, reasons)
