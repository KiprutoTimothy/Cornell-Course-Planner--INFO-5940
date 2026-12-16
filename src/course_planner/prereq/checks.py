"""C11 Parse Checks: decide whether an LLM-parsed rule can be trusted (FR-5.3).

Owner: U2 Prerequisite Engine (Carey). Rules BR-CHK-1 to BR-CHK-8 (functional design Q4:A,
Q5:A). Any failed check stores the rule as unverified, and its verdict is always
"Needs review (unverified parse)" (FR-5.7).
"""

import re
from collections.abc import Callable

from pydantic import BaseModel

from course_planner.prereq.codes import codes_in_text, is_course_code, subject_of
from course_planner.prereq.evaluator import AllOf, AnyOf, ReviewFlag, Rule
from course_planner.prereq.rules import (
    assign_clause_ids,
    codes_in_rule,
    has_group,
    leaf_count,
    logic_key,
    simplify,
)

CHECK_NAMES = (
    "code_format",
    "codes_match_text",
    "codes_in_catalog",
    "keyword_flags",
    "grouping",
    "two_parse_agreement",
)
KEYWORDS = ("equivalent", "permission", "consent", "recommended")


class ParseCheckResult(BaseModel):
    """`verified` is true exactly when `failed_checks` is empty (BR-CHK-7)."""

    verified: bool
    failed_checks: tuple[str, ...]
    rule: Rule  # the first parse, simplified, clause IDs assigned (BR-CHK-8)


def _flags(rule: Rule) -> list[ReviewFlag]:
    if isinstance(rule, ReviewFlag):
        return [rule]
    if isinstance(rule, AllOf | AnyOf):
        return [flag for item in rule.items for flag in _flags(item)]
    return []


def check_llm_parse(
    text: str,
    first: Rule,
    second: Rule,
    known_subjects: frozenset[str],
    catalog_has: Callable[[str], bool],
) -> ParseCheckResult:
    """Run the FR-5.3 checks on two independent LLM parses of the same text.

    Args:
        text: The original prerequisite text.
        first: The first LLM parse; stored if verified.
        second: The second, independent LLM parse.
        known_subjects: Subjects loaded in the catalog; only their codes are looked up.
        catalog_has: Whether a course code exists in the loaded catalog (U1).

    Returns:
        The result with the names of failed checks, in `CHECK_NAMES` order.
    """
    failed: list[str] = []
    codes = codes_in_rule(first)
    well_formed = [code for code in codes if is_course_code(code)]

    if len(well_formed) != len(codes):  # BR-CHK-1
        failed.append("code_format")
    if set(codes) != set(codes_in_text(text)):  # BR-CHK-2, FR-5.3 (a)
        failed.append("codes_match_text")
    if any(  # BR-CHK-3, FR-5.3 (b), Q4:A
        subject_of(code) in known_subjects and not catalog_has(code) for code in well_formed
    ):
        failed.append("codes_in_catalog")

    lowered = text.lower()
    reasons = [flag.reason.lower() for flag in _flags(first)]
    if any(  # BR-CHK-4, FR-5.3 (c)
        keyword in lowered and not any(keyword in reason for reason in reasons)
        for keyword in KEYWORDS
    ):
        failed.append("keyword_flags")

    words = set(re.findall(r"[a-z]+", lowered))
    tidy = simplify(first)
    several = leaf_count(tidy) >= 2
    needs_any = "or" in words
    needs_all = "and" in words or ";" in text
    if several and (
        (needs_any and not has_group(tidy, "any")) or (needs_all and not has_group(tidy, "all"))
    ):  # BR-CHK-5
        failed.append("grouping")

    if logic_key(first) != logic_key(second):  # BR-CHK-6, FR-5.3 (d), Q5:A
        failed.append("two_parse_agreement")

    return ParseCheckResult(
        verified=not failed,
        failed_checks=tuple(failed),
        rule=assign_clause_ids(tidy),
    )
