"""Deterministic prerequisite evaluator (C12) and rule model (C9).

Owner: U2 Prerequisite Engine (Carey). Seeded by U3 Code Generation from the approved
Example 2 in docs/technical-environment.md. U2 Code Generation changes (functional design
Q3:A, Q8:A): `ReviewFlag.clause_id` follows the clause ID format (BR-CLA-3, U3 D9);
`evaluate` takes optional `assumptions` and returns them in `Verdict.assumptions` (FR-5.6);
reasons are listed once each (BR-EVL-8). The evaluation logic itself is unchanged.
"""

from enum import StrEnum
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, Field

from course_planner.prereq.codes import CLAUSE_ID_MAX, CLAUSE_ID_PATTERN


class Status(StrEnum):
    MET = "Met"
    NOT_MET = "Not met"
    NEEDS_REVIEW = "Needs review"


class CourseReq(BaseModel):
    kind: Literal["course"] = "course"
    code: str  # Not pattern-checked here, so Parse Checks can report `code_format` (BR-CHK-1)


class ReviewFlag(BaseModel):
    """A clause code cannot decide, e.g. 'permission of instructor' or 'or equivalent'."""

    kind: Literal["review"] = "review"
    reason: str  # Exact clause text from the catalog: the reason and the checklist label
    # CR-1: the checklist item the student can confirm for this course. Lowercase and
    # hyphens only, so it can never look like a course code (U3 D9, BR-CLA-4).
    clause_id: str = Field(pattern=CLAUSE_ID_PATTERN, max_length=CLAUSE_ID_MAX)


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
    assumptions: tuple[str, ...] = ()  # FR-5.6: default "and/or" reading notes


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
    assumptions: tuple[str, ...] = (),
) -> Verdict:
    """Evaluate a stored prerequisite rule against completed and earlier-planned courses.

    Args:
        rule: Parsed rule, or None when the course has no prerequisites.
        taken: Normalized codes of completed, in-progress, and earlier-term courses.
        original_text: Catalog prerequisite text, always returned for display.
        verified: False when the LLM parse failed the automated checks.
        confirmed_clauses: Clause IDs the student confirmed for this course only (FR-1.9.4).
        assumptions: The stored rule's FR-5.6 notes, returned with the verdict.

    Returns:
        Verdict with status, missing courses, reasons, and the student-confirmed marker.
    """
    if not verified:  # BR-EVL-2
        return Verdict(
            status=Status.NEEDS_REVIEW,
            reasons=("unverified parse",),
            original_text=original_text,
            assumptions=assumptions,
        )
    if rule is None:  # BR-EVL-3
        return Verdict(status=Status.MET, original_text=original_text, assumptions=assumptions)
    result = _evaluate(rule, taken, confirmed_clauses)
    return Verdict(
        status=result.status,
        missing=result.missing,
        reasons=tuple(dict.fromkeys(result.reasons)),  # BR-EVL-8: once each, in order
        original_text=original_text,
        student_confirmed=result.confirmed,
        assumptions=assumptions,
    )


def _evaluate(rule: Rule, taken: frozenset[str], confirmed_clauses: frozenset[str]) -> _Result:
    if isinstance(rule, CourseReq):  # BR-EVL-4
        if rule.code in taken:
            return _Result(Status.MET)
        return _Result(Status.NOT_MET, frozenset({rule.code}))
    if isinstance(rule, ReviewFlag):  # BR-EVL-5
        if rule.clause_id in confirmed_clauses:
            return _Result(Status.MET, confirmed=True)
        return _Result(Status.NEEDS_REVIEW, reasons=(rule.reason,))

    results = [_evaluate(item, taken, confirmed_clauses) for item in rule.items]
    reasons = tuple(reason for result in results for reason in result.reasons)
    met = [result for result in results if result.status is Status.MET]

    if isinstance(rule, AllOf):  # BR-EVL-6
        not_met = [result.missing for result in results if result.status is Status.NOT_MET]
        if not_met:
            return _Result(Status.NOT_MET, frozenset().union(*not_met), reasons)
        if any(result.status is Status.NEEDS_REVIEW for result in results):
            return _Result(Status.NEEDS_REVIEW, reasons=reasons)
        return _Result(Status.MET, confirmed=any(result.confirmed for result in met))

    # AnyOf, BR-EVL-7
    if met:
        # Prefer a branch the student met without relying on a confirmed clause.
        return _Result(Status.MET, confirmed=all(result.confirmed for result in met))
    if any(result.status is Status.NEEDS_REVIEW for result in results):
        return _Result(Status.NEEDS_REVIEW, reasons=reasons)
    cheapest = min((result.missing for result in results), key=lambda m: (len(m), sorted(m)))
    return _Result(Status.NOT_MET, cheapest, reasons)
