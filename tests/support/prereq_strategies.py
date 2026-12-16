"""Reusable Hypothesis generators for U2 tests (PBT-07, business-logic-model.md section 9).

Codes come from the 8-subject core set plus two subjects that are not loaded, with realistic
course numbers. Clauses are real clause wordings. Catalogs are dictionaries of stored rules.
"""

import random
from dataclasses import dataclass

from hypothesis import strategies as st

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    StoredRule,
    codes_in_rule,
)
from course_planner.prereq.codes import clause_slug

CORE_SUBJECTS = ("CS", "INFO", "ORIE", "STSCI", "MATH", "ECE", "BTRY", "ECON")
OTHER_SUBJECTS = ("PHYS", "AEM")
LOADED = frozenset(CORE_SUBJECTS)

# Clause texts with no "and" / "or" inside, as they appear in roster text.
CLAUSE_TEXTS = (
    "permission of instructor",
    "or equivalent",
    "a course in linear algebra",
    "junior standing",
    "consent of the instructor",
    "prior programming experience recommended",
)
# Clause wordings the Pattern Parser recognizes (BR-PAT-3).
PATTERN_CLAUSES = (
    "permission of instructor",
    "permission of the instructor",
    "consent of the instructor",
    "instructor permission",
    "or equivalent",
    "equivalent",
)
# Words outside the parser grammar (P-C10-2).
FOREIGN_WORDS = ("recommended", "concurrently", "standing", "majors", "credit", "Fall", "only")

course_codes = st.builds(
    lambda subject, number: f"{subject} {number}",
    st.sampled_from(CORE_SUBJECTS + OTHER_SUBJECTS),
    st.integers(min_value=1000, max_value=6999),
)
small_codes = st.sampled_from(
    ("CS 1110", "CS 1112", "CS 2110", "CS 2800", "MATH 1920", "MATH 2940", "INFO 2950", "PHYS 1112")
)


def flag(text: str) -> ReviewFlag:
    return ReviewFlag(reason=text, clause_id=clause_slug(text))


def rules(
    codes: st.SearchStrategy[str] = course_codes,
    clauses: tuple[str, ...] = CLAUSE_TEXTS,
    max_leaves: int = 12,
) -> st.SearchStrategy[Rule]:
    """Random rule trees; clause IDs follow the clause text, as after ingestion."""
    leaves: st.SearchStrategy[Rule] = codes.map(lambda c: CourseReq(code=c)) | st.sampled_from(
        clauses
    ).map(flag)
    return st.recursive(
        leaves,
        lambda children: st.lists(children, min_size=1, max_size=3).flatmap(
            lambda items: st.sampled_from([AllOf(items=items), AnyOf(items=items)])
        ),
        max_leaves=max_leaves,
    )


pattern_rules = rules(codes=course_codes, clauses=PATTERN_CLAUSES, max_leaves=10)
confirmations = st.frozensets(st.sampled_from(CLAUSE_TEXTS).map(clause_slug), max_size=4)


def shuffle(rule: Rule, rnd: random.Random) -> Rule:
    """The same rule with every group's items in a random order."""
    if isinstance(rule, CourseReq | ReviewFlag):
        return rule
    items = [shuffle(item, rnd) for item in rule.items]
    rnd.shuffle(items)
    return AllOf(items=items) if isinstance(rule, AllOf) else AnyOf(items=items)


def mentioned(rule: Rule) -> frozenset[str]:
    return frozenset(codes_in_rule(rule))


def stored(course: str, rule: Rule | None, verified: bool = True) -> StoredRule:
    return StoredRule(
        course=course,
        kind="prerequisite",
        original_text=f"Prerequisite text for {course}.",
        rule=rule,
        verified=verified,
        method="pattern" if verified else "llm",
    )


@dataclass(frozen=True)
class Catalog:
    """Stored prerequisite rules by course; `codes` lists every course, target last."""

    codes: tuple[str, ...]
    table: dict[str, StoredRule]

    def rule_for(self, code: str) -> StoredRule | None:
        return self.table.get(code)

    @property
    def target(self) -> str:
        return self.codes[-1]


@st.composite
def acyclic_catalogs(draw: st.DrawFn, max_codes: int = 7, allow_unverified: bool = True) -> Catalog:
    """Each course may only need earlier courses, so there is no cycle (P-C13-2 to P-C13-4)."""
    codes = tuple(sorted(draw(st.lists(course_codes, min_size=2, max_size=max_codes, unique=True))))
    table: dict[str, StoredRule] = {}
    for index, code in enumerate(codes):
        if index == 0:
            continue  # the first course never has a rule
        if index < len(codes) - 1 and not draw(st.booleans()):
            continue  # some middle courses have no rule; the target always has one
        earlier = st.sampled_from(codes[:index])
        rule = draw(rules(codes=earlier, clauses=CLAUSE_TEXTS[:3], max_leaves=5))
        verified = not (allow_unverified and draw(st.integers(0, 4)) == 0)  # about 1 in 5
        table[code] = stored(code, rule, verified)
    return Catalog(codes, table)


@st.composite
def any_catalogs(draw: st.DrawFn, max_codes: int = 6) -> Catalog:
    """Rules over all courses, so cycles and self-references can occur (P-C13-5)."""
    codes = tuple(draw(st.lists(small_codes, min_size=1, max_size=max_codes, unique=True)))
    table: dict[str, StoredRule] = {}
    for code in codes:
        if draw(st.booleans()):
            rule = draw(rules(codes=st.sampled_from(codes), clauses=CLAUSE_TEXTS[:2], max_leaves=4))
            table[code] = stored(code, rule)
    return Catalog(codes, table)
