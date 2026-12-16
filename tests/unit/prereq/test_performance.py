"""Timing tests: NFR-S-PERF-4, NFR-U2-1, NFR-U2-2 (business-logic-model.md section 8)."""

import time

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    build_chain,
    evaluate,
    parse_pattern,
)
from tests.support.fixture_catalog import standard_catalog


def _wide_rule() -> AllOf:
    groups = [
        AnyOf(
            items=[CourseReq(code=f"CS {2000 + 4 * i + j}") for j in range(3)]
            + [ReviewFlag(reason="or equivalent", clause_id=f"or-equivalent-{i + 2}")]
        )
        for i in range(10)
    ]
    return AllOf(items=groups)  # 40 leaves


def test_evaluate_one_course_under_50_ms() -> None:
    rule = _wide_rule()
    taken = frozenset(f"CS {2000 + n}" for n in range(0, 40, 2))
    start = time.perf_counter()
    for _ in range(20):
        evaluate(rule, taken, "text")
    assert (time.perf_counter() - start) / 20 < 0.05


def test_build_chain_on_fixture_under_50_ms() -> None:
    catalog = standard_catalog()
    codes = list(catalog.courses)
    start = time.perf_counter()
    for code in codes:
        build_chain(code, frozenset(), lambda c: catalog.get_rule(c, "prerequisite"))
    assert (time.perf_counter() - start) / len(codes) < 0.05


def test_parser_on_long_adversarial_text_under_50_ms() -> None:
    texts = [
        "(" * 9 + "CS 2110" + ")" * 9,
        "CS 2110 or " * 90 + "CS 2110",
        "CS 2110 and" + " " * 980,
        "permission of " * 70,
    ]
    for text in texts:
        start = time.perf_counter()
        parse_pattern(text)
        assert time.perf_counter() - start < 0.05
