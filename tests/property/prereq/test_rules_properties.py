"""Property-based tests for C9 (P-C9-1 to P-C9-5, business-logic-model.md section 9)."""

import random

from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter

from course_planner.prereq import (
    AllOf,
    AnyOf,
    ReviewFlag,
    Rule,
    StoredRule,
    assign_clause_ids,
    canonical,
    evaluate,
    is_clause_id,
    is_course_code,
    simplify,
)
from course_planner.prereq.rules import clauses_in_rule
from tests.support.prereq_strategies import confirmations, course_codes, rules, shuffle

RULE = TypeAdapter(Rule)


@given(rule=rules())
def test_p_c9_1_rule_json_round_trip(rule: Rule) -> None:
    assert RULE.validate_json(RULE.dump_json(rule)) == rule


@given(
    rule=st.none() | rules(),
    verified=st.booleans(),
    notes=st.lists(st.text(max_size=40), max_size=2).map(tuple),
)
def test_p_c9_1_stored_rule_json_round_trip(
    rule: Rule | None, verified: bool, notes: tuple[str, ...]
) -> None:
    stored = StoredRule(
        course="CS 4780",
        kind="prerequisite",
        original_text="text",
        rule=rule,
        verified=verified,
        method="llm",
        assumptions=notes,
    )
    assert StoredRule.model_validate_json(stored.model_dump_json()) == stored


@given(rule=rules())
def test_p_c9_2_simplify_and_canonical_are_idempotent(rule: Rule) -> None:
    assert simplify(simplify(rule)) == simplify(rule)
    assert canonical(canonical(rule)) == canonical(rule)


@given(
    rule=rules(),
    taken=st.frozensets(course_codes, max_size=6),
    confirmed=confirmations,
)
def test_p_c9_3_normal_forms_keep_the_verdict(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    def key(r: Rule) -> tuple[object, ...]:
        v = evaluate(r, taken, "text", confirmed_clauses=confirmed)
        return (v.status, v.missing, v.student_confirmed)

    assert key(simplify(rule)) == key(rule)
    assert key(canonical(rule)) == key(rule)


@given(rule=rules(), rnd=st.randoms(use_true_random=False))
def test_p_c9_4_item_order_does_not_change_canonical(rule: Rule, rnd: random.Random) -> None:
    assert canonical(shuffle(rule, rnd)) == canonical(rule)


@given(rule=rules())
def test_p_c9_5_clause_ids_unique_valid_and_stable(rule: Rule) -> None:
    once = assign_clause_ids(rule)
    assert assign_clause_ids(once) == once
    flags: list[ReviewFlag] = []

    def collect(node: Rule) -> None:
        if isinstance(node, ReviewFlag):
            flags.append(node)
        elif isinstance(node, AllOf | AnyOf):
            for item in node.items:
                collect(item)

    collect(once)
    ids = [flag.clause_id for flag in flags]
    assert len(ids) == len(set(ids))
    assert all(is_clause_id(i) and not is_course_code(i) for i in ids)
    assert len(clauses_in_rule(once)) == len(flags)
