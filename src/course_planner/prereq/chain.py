"""C13 Chain Builder: the full prerequisite chain for a target course (FR-5.9, US-5.3).

Owner: U2 Prerequisite Engine (Carey). Rules BR-CHN-1 to BR-CHN-8 (functional design Q6:A,
Q7:A); algorithm in business-logic-model.md section 5. U3's `ChainBuilder` port uses
`build_chain(code, taken, rule_for).missing_courses`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from course_planner.prereq.evaluator import CourseReq, ReviewFlag, Rule
from course_planner.prereq.rules import StoredRule

MAX_CHAIN_NODES = 400
MAX_OPTIONS = 64
DEFAULT_MAX_DEPTH = 6

ChainNote = Literal["none", "no_rule", "unverified", "cycle", "depth_limit", "node_limit"]


class ChainClause(BaseModel):
    """A clause in `course`'s rule."""

    kind: Literal["clause"] = "clause"
    course: str
    clause_id: str
    label: str
    on_path: bool = False


class ChainGroup(BaseModel):
    """Mirrors `AllOf` ("all") and `AnyOf` ("any")."""

    kind: Literal["all", "any"]
    items: list["ChainItem"]


class ChainCourse(BaseModel):
    """One course in the tree; `requirement` is its rule as a tree, if the walk went on."""

    kind: Literal["course"] = "course"
    code: str
    taken: bool = False
    on_path: bool = False
    note: ChainNote = "none"
    original_text: str = ""
    requirement: "ChainItem | None" = None


ChainNode = ChainCourse | ChainClause | ChainGroup
ChainItem = Annotated[ChainNode, Field(discriminator="kind")]
ChainGroup.model_rebuild()
ChainCourse.model_rebuild()


class PrereqChain(BaseModel):
    """The chain for `target`, with the shortest missing path marked (BR-CHN-5, BR-CHN-6)."""

    target: str
    root: ChainCourse
    missing_courses: frozenset[str]
    clauses_on_path: tuple[tuple[str, str], ...]  # (course, clause ID)
    has_cycle: bool = False
    truncated: bool = False


_Option = tuple[frozenset[str], frozenset[tuple[str, str]]]  # (courses, clauses)
_EMPTY: _Option = (frozenset(), frozenset())


def _key(option: _Option) -> tuple[int, int, list[str], list[tuple[str, str]]]:
    """BR-CHN-5: fewest courses, fewest clauses, then codes and clauses A to Z."""
    courses, clauses = option
    return (len(courses), len(clauses), sorted(courses), sorted(clauses))


@dataclass
class _Walk:
    taken: frozenset[str]
    rule_for: Callable[[str], StoredRule | None]
    max_depth: int
    nodes: int = 0
    has_cycle: bool = False
    truncated: bool = False
    cycles_seen: int = 0
    memo: dict[tuple[str, int], tuple[ChainCourse, list[_Option]]] = field(default_factory=dict)

    def prune(self, options: list[_Option]) -> list[_Option]:
        """Drop duplicates and options that contain another option; keep the best 64."""
        kept: list[_Option] = []
        for courses, clauses in sorted(set(options), key=_key):
            if any(k_courses <= courses and k_clauses <= clauses for k_courses, k_clauses in kept):
                continue
            kept.append((courses, clauses))
        if len(kept) > MAX_OPTIONS:  # BR-CHN-4
            self.truncated = True
            kept = kept[:MAX_OPTIONS]
        return kept

    def course(
        self, code: str, path: frozenset[str], depth: int
    ) -> tuple[ChainCourse, list[_Option]]:
        """A course node and its options (BR-CHN-2, BR-CHN-3, BR-CHN-7)."""
        self.nodes += 1
        if code in self.taken:
            return ChainCourse(code=code, taken=True), [_EMPTY]
        itself: list[_Option] = [(frozenset({code}), frozenset())]
        if code in path:
            self.has_cycle = True
            self.cycles_seen += 1
            return ChainCourse(code=code, note="cycle"), itself
        if (code, depth) in self.memo:  # shared prerequisite: reuse, do not re-walk
            return self.memo[(code, depth)]
        cycles_before = self.cycles_seen
        result = self._expand(code, path, depth, itself)
        if self.cycles_seen == cycles_before:  # no cycle below, so the result is path-free
            self.memo[(code, depth)] = result
        return result

    def _expand(
        self, code: str, path: frozenset[str], depth: int, itself: list[_Option]
    ) -> tuple[ChainCourse, list[_Option]]:
        if depth > self.max_depth:
            self.truncated = True
            return ChainCourse(code=code, note="depth_limit"), itself
        if self.nodes > MAX_CHAIN_NODES:
            self.truncated = True
            return ChainCourse(code=code, note="node_limit"), itself
        stored = self.rule_for(code)
        if stored is None or stored.rule is None:
            text = stored.original_text if stored else ""
            return ChainCourse(code=code, note="no_rule", original_text=text), itself
        if not stored.verified:  # shown, not followed or counted (FR-5.7)
            shown, _ = self.rule(stored.rule, code, path, depth + 1, follow=False)
            node = ChainCourse(
                code=code, note="unverified", original_text=stored.original_text, requirement=shown
            )
            return node, itself
        requirement, options = self.rule(stored.rule, code, path | {code}, depth + 1, follow=True)
        node = ChainCourse(code=code, original_text=stored.original_text, requirement=requirement)
        return node, self.prune([(courses | {code}, clauses) for courses, clauses in options])

    def rule(
        self, rule: Rule, owner: str, path: frozenset[str], depth: int, follow: bool
    ) -> tuple[ChainNode, list[_Option]]:
        """A rule as a tree, and its options (BR-CHN-1, BR-CHN-4)."""
        if isinstance(rule, CourseReq):
            if follow:
                return self.course(rule.code, path, depth)
            self.nodes += 1
            return ChainCourse(code=rule.code, taken=rule.code in self.taken), [_EMPTY]
        if isinstance(rule, ReviewFlag):
            self.nodes += 1
            clause = ChainClause(course=owner, clause_id=rule.clause_id, label=rule.reason)
            return clause, [(frozenset(), frozenset({(owner, rule.clause_id)}))]
        parts = [self.rule(item, owner, path, depth, follow) for item in rule.items]
        group = ChainGroup(kind=rule.kind, items=[node for node, _ in parts])
        if rule.kind == "any":
            return group, self.prune([option for _, options in parts for option in options])
        combined: list[_Option] = [_EMPTY]
        for _, options in parts:
            combined = self.prune([(a[0] | b[0], a[1] | b[1]) for a in combined for b in options])
        return group, combined


def _mark(
    node: ChainNode, courses: frozenset[str], clauses: frozenset[tuple[str, str]]
) -> ChainNode:
    if isinstance(node, ChainCourse):
        requirement = _mark(node.requirement, courses, clauses) if node.requirement else None
        return node.model_copy(update={"on_path": node.code in courses, "requirement": requirement})
    if isinstance(node, ChainClause):
        return node.model_copy(update={"on_path": (node.course, node.clause_id) in clauses})
    return node.model_copy(update={"items": [_mark(item, courses, clauses) for item in node.items]})


def build_chain(
    target: str,
    taken: frozenset[str],
    rule_for: Callable[[str], StoredRule | None],
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> PrereqChain:
    """Build `target`'s prerequisite chain down to taken courses or courses with no rule.

    Args:
        target: The course the student wants.
        taken: Completed, in-progress, and checklist-confirmed codes (BR-EVL-1).
        rule_for: The stored prerequisite rule of a course (U1 `CatalogStore.get_rule`).
        max_depth: Levels below the target to follow (Q7:A).

    Returns:
        The tree, the smallest set of missing courses, and the clauses that path relies on.
    """
    walk = _Walk(taken=taken, rule_for=rule_for, max_depth=max_depth)
    root, options = walk.course(target, frozenset(), 0)
    courses, clauses = options[0]
    missing = courses - {target}  # BR-CHN-6
    marked = _mark(root, missing, clauses)
    assert isinstance(marked, ChainCourse)
    return PrereqChain(
        target=target,
        root=marked,
        missing_courses=missing,
        clauses_on_path=tuple(sorted(clauses)),
        has_cycle=walk.has_cycle,
        truncated=walk.truncated,
    )
