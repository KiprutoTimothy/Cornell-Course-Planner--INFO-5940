"""Stored rule (C9) and rule helpers.

Owner: U2 Prerequisite Engine (Carey). `StoredRule` was seeded by U3 Code Generation from
component-methods.md C9 and is unchanged. U2 adds the pure helpers below (functional design,
domain-entities.md section 2.3) and `evaluate_stored` (Q8:A).
"""

from typing import Literal

from pydantic import BaseModel

from course_planner.prereq.codes import CLAUSE_ID_MAX, clause_key, clause_slug
from course_planner.prereq.evaluator import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    Verdict,
    evaluate,
)

RuleKind = Literal["prerequisite", "corequisite"]


class StoredRule(BaseModel):
    """A course's parsed prerequisite or corequisite rule, as stored in the snapshot."""

    course: str
    kind: RuleKind
    original_text: str
    rule: Rule | None
    verified: bool
    method: Literal["pattern", "llm"]
    assumptions: tuple[str, ...] = ()  # FR-5.6 default "and/or" reading notes


def evaluate_stored(
    stored: StoredRule | None,
    taken: frozenset[str],
    confirmed_clauses: frozenset[str] = frozenset(),
) -> Verdict:
    """`evaluate` for a stored rule in one call, assumptions included (Q8:A, BR-EVL-8).

    No stored rule means no prerequisites (BR-EVL-3).
    """
    if stored is None:
        return evaluate(None, taken, "")
    return evaluate(
        stored.rule,
        taken,
        stored.original_text,
        verified=stored.verified,
        confirmed_clauses=confirmed_clauses,
        assumptions=stored.assumptions,
    )


# Reading a rule ------------------------------------------------------------------------------


def _leaves(rule: Rule) -> list[CourseReq | ReviewFlag]:
    if isinstance(rule, CourseReq | ReviewFlag):
        return [rule]
    return [leaf for item in rule.items for leaf in _leaves(item)]


def codes_in_rule(rule: Rule | None) -> tuple[str, ...]:
    """Course codes a rule names, in text order, each once."""
    if rule is None:
        return ()
    return tuple(dict.fromkeys(leaf.code for leaf in _leaves(rule) if isinstance(leaf, CourseReq)))


def clauses_in_rule(rule: Rule | None) -> tuple[ReviewFlag, ...]:
    """Clauses a rule names, in text order, one per clause ID."""
    if rule is None:
        return ()
    seen: dict[str, ReviewFlag] = {}
    for leaf in _leaves(rule):
        if isinstance(leaf, ReviewFlag):
            seen.setdefault(leaf.clause_id, leaf)
    return tuple(seen.values())


def leaf_count(rule: Rule) -> int:
    """Number of course and clause leaves in a rule."""
    return len(_leaves(rule))


def has_group(rule: Rule, kind: Literal["all", "any"]) -> bool:
    """True when the rule contains an `AllOf` ("all") or `AnyOf` ("any") anywhere."""
    if isinstance(rule, CourseReq | ReviewFlag):
        return False
    return rule.kind == kind or any(has_group(item, kind) for item in rule.items)


# Normal forms --------------------------------------------------------------------------------


def _json(rule: Rule) -> str:
    return rule.model_dump_json()


def _group(kind: Literal["all", "any"], items: list[Rule]) -> Rule:
    return AllOf(items=items) if kind == "all" else AnyOf(items=items)


def _tidy(rule: Rule, sort: bool) -> Rule:
    if isinstance(rule, CourseReq | ReviewFlag):
        return rule
    flat: list[Rule] = []
    for item in rule.items:
        tidy = _tidy(item, sort)
        if not isinstance(tidy, CourseReq | ReviewFlag) and tidy.kind == rule.kind:
            flat.extend(tidy.items)  # same-kind group inside a group: flatten
        else:
            flat.append(tidy)
    seen: dict[str, Rule] = {}
    for item in flat:
        seen.setdefault(_json(item), item)  # duplicates removed, first one kept
    items = list(seen.values())
    if sort:
        items.sort(key=_json)
    if len(items) == 1:
        return items[0]
    return _group(rule.kind, items)


def simplify(rule: Rule) -> Rule:
    """Same meaning, tidier shape; item order kept (domain-entities.md 2.3)."""
    return _tidy(rule, sort=False)


def canonical(rule: Rule) -> Rule:
    """`simplify` with items sorted: equal meaning-preserving shapes compare equal (Q5:A)."""
    return _tidy(rule, sort=True)


def _by_meaning(rule: Rule) -> Rule:
    if isinstance(rule, CourseReq):
        return rule
    if isinstance(rule, ReviewFlag):
        return ReviewFlag(reason=clause_key(rule.reason), clause_id="clause")
    return _group(rule.kind, [_by_meaning(item) for item in rule.items])


def logic_key(rule: Rule) -> str:
    """Comparison key: canonical form with clauses compared by meaning, not ID (BR-CHK-6)."""
    return _json(canonical(_by_meaning(rule)))


def assign_clause_ids(rule: Rule) -> Rule:
    """Give every clause an ID from its text, unique within the rule (BR-CLA-3)."""
    assigned: set[str] = set()

    def visit(node: Rule) -> Rule:
        if isinstance(node, CourseReq):
            return node
        if isinstance(node, ReviewFlag):
            base = clause_slug(node.reason)
            clause_id, n = base, 1
            while clause_id in assigned:
                n += 1
                suffix = f"-{n}"
                clause_id = base[: CLAUSE_ID_MAX - len(suffix)].rstrip("-") + suffix
            assigned.add(clause_id)
            return ReviewFlag(reason=node.reason, clause_id=clause_id)
        return _group(node.kind, [visit(item) for item in node.items])

    return visit(rule)


def format_rule(rule: Rule) -> str:
    """Readable text with full parentheses, e.g. "(CS 1110 or CS 1112) and MATH 1920"."""
    if isinstance(rule, CourseReq):
        return rule.code
    if isinstance(rule, ReviewFlag):
        words = rule.reason.split()
        if len(words) > 1 and words[0].lower() == "or":
            words = words[1:]  # "or equivalent" reads as "equivalent" inside a group
        return " ".join(words)
    if len(rule.items) == 1:
        return format_rule(rule.items[0])
    joiner = " and " if rule.kind == "all" else " or "
    parts = []
    for item in rule.items:
        inner = _unwrap(item)
        text = format_rule(inner)
        parts.append(text if isinstance(inner, CourseReq | ReviewFlag) else f"({text})")
    return joiner.join(parts)


def _unwrap(rule: Rule) -> Rule:
    while not isinstance(rule, CourseReq | ReviewFlag) and len(rule.items) == 1:
        rule = rule.items[0]
    return rule
