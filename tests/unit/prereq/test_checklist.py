"""Example-based tests for C14 (US-1.4, US-5.2, FR-1.9, FR-5.7, BR-CKL)."""

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    Status,
    StoredRule,
    build_checklist,
    evaluate_stored,
    is_course_code,
)

LOADED = frozenset({"CS", "INFO", "MATH", "ORIE", "STSCI", "ECE", "BTRY", "ECON"})
TEXT = "CS 2110 and a course in linear algebra, or permission of instructor"
LA = ReviewFlag(reason="a course in linear algebra", clause_id="a-course-in-linear-algebra")
POI = ReviewFlag(reason="permission of instructor", clause_id="permission-of-instructor")
RULE = AnyOf(items=[AllOf(items=[CourseReq(code="CS 2110"), LA]), POI])


def stored(
    rule: Rule | None, text: str = TEXT, verified: bool = True, course: str = "CS 4780"
) -> StoredRule:
    return StoredRule(
        course=course,
        kind="prerequisite",
        original_text=text,
        rule=rule,
        verified=verified,
        method="llm",
    )


def test_codes_and_clauses_are_separate_items() -> None:
    # US-1.4 acceptance criterion 3.
    checklist = build_checklist(stored(RULE), frozenset(), frozenset(), LOADED)
    assert [(i.kind, i.label) for i in checklist.items] == [
        ("course", "CS 2110"),
        ("clause", "a course in linear algebra"),
        ("clause", "permission of instructor"),
    ]
    assert [i.item_id for i in checklist.items] == [
        "CS 2110",
        "a-course-in-linear-algebra",
        "permission-of-instructor",
    ]
    assert checklist.original_text == TEXT
    assert checklist.note == ""


def test_satisfied_items_are_marked() -> None:
    checklist = build_checklist(
        stored(RULE), frozenset({"CS 2110"}), frozenset({"permission-of-instructor"}), LOADED
    )
    assert [i.satisfied for i in checklist.items] == [True, False, True]


def test_code_outside_loaded_catalog_is_flagged() -> None:
    # US-1.4: PHYS is not a loaded subject.
    rule = AnyOf(items=[CourseReq(code="PHYS 1112"), CourseReq(code="MATH 1920")])
    checklist = build_checklist(
        stored(rule, "PHYS 1112 or MATH 1920"), frozenset({"PHYS 1112"}), frozenset(), LOADED
    )
    phys, math = checklist.items
    assert phys.outside_catalog and phys.satisfied
    assert not math.outside_catalog


def test_clause_confirmed_for_another_course_does_not_count() -> None:
    # US-1.4: confirmations stay with their course (FR-1.9.4). The caller passes this
    # course's confirmations only, so another course's confirmation never arrives here.
    other = build_checklist(stored(RULE, course="INFO 4100"), frozenset(), frozenset(), LOADED)
    assert not any(i.satisfied for i in other.items)
    verdict = evaluate_stored(stored(RULE, course="INFO 4100"), frozenset())
    assert verdict.status is Status.NEEDS_REVIEW


def test_or_equivalent_items_carry_their_group_as_context() -> None:
    e1 = ReviewFlag(reason="or equivalent", clause_id="or-equivalent")
    e2 = ReviewFlag(reason="or equivalent", clause_id="or-equivalent-2")
    rule = AllOf(
        items=[
            AnyOf(items=[CourseReq(code="INFO 2950"), e1]),
            AnyOf(items=[CourseReq(code="CS 1110"), e2]),
        ]
    )
    checklist = build_checklist(
        stored(rule, "INFO 2950 or equivalent, CS 1110 or equivalent"),
        frozenset(),
        frozenset(),
        LOADED,
    )
    clauses = [i for i in checklist.items if i.kind == "clause"]
    assert [(i.item_id, i.context) for i in clauses] == [
        ("or-equivalent", ("INFO 2950",)),
        ("or-equivalent-2", ("CS 1110",)),
    ]


def test_unverified_rule_lists_codes_from_text_only() -> None:
    # FR-5.7, US-5.2: codes found in the text; no clause items; verdict stays Needs review.
    text = (
        "Recommended prerequisite for programmers: CS 2110, or permission of instructor. "
        "Recommended prerequisite for designers: INFO 2450 or 1300."
    )
    record = stored(RULE, text=text, verified=False)
    checklist = build_checklist(record, frozenset({"CS 2110"}), frozenset(), LOADED)
    assert [i.item_id for i in checklist.items] == ["CS 2110", "INFO 2450", "INFO 1300"]
    assert all(i.kind == "course" for i in checklist.items)
    assert "Needs review (unverified parse)" in checklist.note
    verdict = evaluate_stored(record, frozenset({"CS 2110", "INFO 2450", "INFO 1300"}))
    assert verdict.status is Status.NEEDS_REVIEW
    assert verdict.reasons == ("unverified parse",)


def test_no_rule_gives_empty_checklist() -> None:
    assert build_checklist(stored(None, text=""), frozenset(), frozenset(), LOADED).items == ()


def test_duplicate_codes_appear_once() -> None:
    rule = AnyOf(
        items=[
            AllOf(items=[CourseReq(code="CS 2110"), CourseReq(code="MATH 2940")]),
            AllOf(items=[CourseReq(code="CS 2110"), POI]),
        ]
    )
    checklist = build_checklist(stored(rule), frozenset(), frozenset(), LOADED)
    ids = [i.item_id for i in checklist.items]
    assert ids == ["CS 2110", "MATH 2940", "permission-of-instructor"]
    assert [is_course_code(i) for i in ids] == [True, True, False]
