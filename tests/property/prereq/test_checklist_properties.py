"""Property-based tests for C14 (P-C14-1 to P-C14-5; technical environment PBT list)."""

from hypothesis import given
from hypothesis import strategies as st

from course_planner.prereq import (
    Rule,
    StoredRule,
    build_checklist,
    clauses_in_rule,
    codes_in_rule,
    codes_in_text,
    format_rule,
    is_clause_id,
    is_course_code,
)
from course_planner.prereq.codes import subject_of
from tests.support.prereq_strategies import (
    LOADED,
    confirmations,
    course_codes,
    rules,
    small_codes,
)

ck_rules = rules(codes=small_codes | course_codes)
taken_sets = st.frozensets(small_codes, max_size=5)


def record(rule: Rule | None, text: str, verified: bool) -> StoredRule:
    return StoredRule(
        course="CS 4780",
        kind="prerequisite",
        original_text=text,
        rule=rule,
        verified=verified,
        method="llm",
    )


@given(rule=ck_rules, taken=taken_sets, confirmed=confirmations)
def test_p_c14_1_items_are_exactly_the_named_codes_and_clauses(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    checklist = build_checklist(record(rule, format_rule(rule), True), taken, confirmed, LOADED)
    ids = [item.item_id for item in checklist.items]
    expected = set(codes_in_rule(rule)) | {flag.clause_id for flag in clauses_in_rule(rule)}
    assert len(ids) == len(set(ids))
    assert set(ids) == expected


@given(rule=ck_rules)
def test_p_c14_2_course_ids_look_like_codes_and_clause_ids_never_do(rule: Rule) -> None:
    checklist = build_checklist(record(rule, "", True), frozenset(), frozenset(), LOADED)
    for item in checklist.items:
        if item.kind == "course":
            assert is_course_code(item.item_id)
        else:
            assert is_clause_id(item.item_id) and not is_course_code(item.item_id)


@given(rule=ck_rules, taken=taken_sets, confirmed=confirmations)
def test_p_c14_3_satisfied_exactly_when_taken_or_confirmed_here(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    checklist = build_checklist(record(rule, "", True), taken, confirmed, LOADED)
    for item in checklist.items:
        done = item.item_id in taken if item.kind == "course" else item.item_id in confirmed
        assert item.satisfied == done


@given(
    rule=ck_rules,
    noise=st.lists(
        st.sampled_from(["recommended", "or", "and", "2110", ",", "Fall 2025"]), max_size=4
    ),
)
def test_p_c14_4_unverified_lists_only_codes_found_in_text(rule: Rule, noise: list[str]) -> None:
    text = " ".join([format_rule(rule), *noise])
    checklist = build_checklist(record(rule, text, False), frozenset(), frozenset(), LOADED)
    assert [item.item_id for item in checklist.items] == list(codes_in_text(text))
    assert all(item.kind == "course" for item in checklist.items)
    assert checklist.note


@given(rule=ck_rules, loaded=st.frozensets(st.sampled_from(sorted(LOADED | {"PHYS", "AEM"}))))
def test_p_c14_5_outside_catalog_exactly_when_subject_not_loaded(
    rule: Rule, loaded: frozenset[str]
) -> None:
    checklist = build_checklist(record(rule, "", True), frozenset(), frozenset(), loaded)
    for item in checklist.items:
        if item.kind == "course":
            assert item.outside_catalog == (subject_of(item.item_id) not in loaded)
        else:
            assert not item.outside_catalog
