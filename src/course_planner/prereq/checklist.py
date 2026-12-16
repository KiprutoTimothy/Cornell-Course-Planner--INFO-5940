"""C14 Checklist Builder (CR-1): a course's rule as the checklist the student sees (FR-1.9.2).

Owner: U2 Prerequisite Engine (Carey). Rules BR-CKL-1 to BR-CKL-6 (functional design Q10:A);
algorithm in business-logic-model.md section 6. What a ticked item does to the profile is
U3's Plan Editor (C20); U2 only describes the items.
"""

from typing import Literal

from pydantic import BaseModel

from course_planner.prereq.codes import codes_in_text, subject_of
from course_planner.prereq.evaluator import AnyOf, CourseReq, ReviewFlag, Rule
from course_planner.prereq.rules import RuleKind, StoredRule

UNVERIFIED_NOTE = (
    "Needs review (unverified parse). Checking these courses adds them to your completed "
    "courses, but this course's verdict stays Needs review because its rule could not be "
    "checked automatically."
)


class ChecklistItem(BaseModel):
    """One checkbox. Course items use the code as ID; clause items use the clause ID (U3 D9)."""

    item_id: str
    kind: Literal["course", "clause"]
    label: str
    satisfied: bool
    outside_catalog: bool = False  # course items only: subject not loaded (C2:A)
    context: tuple[str, ...] = ()  # clause items only: codes in the same "or" group


class Checklist(BaseModel):
    course: str
    kind: RuleKind
    original_text: str
    verified: bool
    items: tuple[ChecklistItem, ...]
    note: str = ""


def build_checklist(
    stored: StoredRule,
    taken: frozenset[str],
    confirmed_clauses: frozenset[str],
    loaded_subjects: frozenset[str],
) -> Checklist:
    """List every course code and every clause in a course's rule as checklist items.

    Args:
        stored: The course's stored prerequisite or corequisite rule.
        taken: Completed, in-progress, and checklist-confirmed codes.
        confirmed_clauses: Clause IDs confirmed for this course only (FR-1.9.4).
        loaded_subjects: Subjects in the loaded catalog.

    Returns:
        The checklist. Unverified rules list only the codes in the text (FR-5.7).
    """
    items: dict[str, ChecklistItem] = {}

    def add_course(code: str) -> None:
        items.setdefault(
            code,
            ChecklistItem(
                item_id=code,
                kind="course",
                label=code,
                satisfied=code in taken,
                outside_catalog=subject_of(code) not in loaded_subjects,
            ),
        )

    def walk(rule: Rule, siblings: tuple[str, ...]) -> None:
        if isinstance(rule, CourseReq):
            add_course(rule.code)
        elif isinstance(rule, ReviewFlag):
            items.setdefault(
                rule.clause_id,
                ChecklistItem(
                    item_id=rule.clause_id,
                    kind="clause",
                    label=rule.reason,
                    satisfied=rule.clause_id in confirmed_clauses,
                    context=siblings,
                ),
            )
        else:
            codes = tuple(item.code for item in rule.items if isinstance(item, CourseReq))
            for item in rule.items:
                walk(item, codes if isinstance(rule, AnyOf) else ())

    note = ""
    if not stored.verified:  # BR-CKL-2
        for code in codes_in_text(stored.original_text):
            add_course(code)
        note = UNVERIFIED_NOTE
    elif stored.rule is not None:  # BR-CKL-1; no rule gives no items (BR-CKL-5)
        walk(stored.rule, ())

    return Checklist(
        course=stored.course,
        kind=stored.kind,
        original_text=stored.original_text,
        verified=stored.verified,
        items=tuple(items.values()),
        note=note,
    )
