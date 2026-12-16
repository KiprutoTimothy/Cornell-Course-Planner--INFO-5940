"""Example-based tests for C13 (FR-5.9, US-5.3, BR-CHN)."""

from course_planner.planner.ports import ChainBuilder
from course_planner.prereq import (
    AllOf,
    AnyOf,
    ChainClause,
    ChainCourse,
    ChainGroup,
    CourseReq,
    ReviewFlag,
    Rule,
    StoredRule,
    build_chain,
)
from tests.support.fixture_catalog import reference_chain, standard_catalog


def stored(course: str, rule: Rule | None, verified: bool = True) -> StoredRule:
    return StoredRule(
        course=course,
        kind="prerequisite",
        original_text=f"text {course}",
        rule=rule,
        verified=verified,
        method="pattern" if verified else "llm",
    )


def walk(node: object) -> list[object]:
    out = [node]
    if isinstance(node, ChainCourse) and node.requirement is not None:
        out += walk(node.requirement)
    if isinstance(node, ChainGroup):
        for item in node.items:
            out += walk(item)
    return out


def test_ml_course_for_student_with_nothing_taken() -> None:
    # US-5.3 / J2.3: CS 4780 needs CS 2110, MATH 2940, and "or equivalent".
    catalog = standard_catalog()
    chain = build_chain("CS 4780", frozenset(), lambda c: catalog.get_rule(c, "prerequisite"))
    assert chain.missing_courses == frozenset({"CS 2110", "CS 1110", "MATH 2940", "MATH 1920"})
    assert chain.clauses_on_path == (("CS 4780", "cs4780-equiv"),)
    assert not chain.has_cycle
    assert not chain.truncated
    marked = {n.code for n in walk(chain.root) if isinstance(n, ChainCourse) and n.on_path}
    assert marked == chain.missing_courses
    clause = [n for n in walk(chain.root) if isinstance(n, ChainClause)]
    assert clause[0].on_path


def test_chain_stops_at_taken_courses() -> None:
    catalog = standard_catalog()
    chain = build_chain(
        "CS 4780",
        frozenset({"CS 2110", "MATH 1920"}),
        lambda c: catalog.get_rule(c, "prerequisite"),
    )
    assert chain.missing_courses == frozenset({"MATH 2940"})
    taken_nodes = [n for n in walk(chain.root) if isinstance(n, ChainCourse) and n.taken]
    assert {n.code for n in taken_nodes} == {"CS 2110", "MATH 1920"}
    assert all(n.requirement is None for n in taken_nodes)


def test_taken_target_has_empty_chain() -> None:
    chain = build_chain("CS 2110", frozenset({"CS 2110"}), lambda c: None)
    assert chain.root.taken
    assert chain.missing_courses == frozenset()


def test_course_without_rule_is_a_leaf() -> None:
    chain = build_chain("CS 1110", frozenset(), lambda c: None)
    assert chain.root.note == "no_rule"
    assert chain.missing_courses == frozenset()


def test_shared_prerequisite_is_counted_once() -> None:
    # AllOf(AnyOf(A, B), AnyOf(B, C)) needs only B; a per-group pick would take A and B.
    a, b, cc = (CourseReq(code=x) for x in ("CS 1110", "CS 1112", "CS 1133"))
    table = {"CS 3110": stored("CS 3110", AllOf(items=[AnyOf(items=[a, b]), AnyOf(items=[b, cc])]))}
    assert build_chain("CS 3110", frozenset(), table.get).missing_courses == frozenset({"CS 1112"})


def test_cycle_stops_and_is_reported() -> None:
    table = {
        "CS 3110": stored("CS 3110", CourseReq(code="CS 3111")),
        "CS 3111": stored("CS 3111", CourseReq(code="CS 3110")),
    }
    chain = build_chain("CS 3110", frozenset(), table.get)
    assert chain.has_cycle
    assert chain.missing_courses == frozenset({"CS 3111"})
    notes = {n.note for n in walk(chain.root) if isinstance(n, ChainCourse)}
    assert "cycle" in notes


def test_depth_limit_stops_and_is_reported() -> None:
    codes = [f"CS {1000 + i}" for i in range(10)]
    table = {codes[i]: stored(codes[i], CourseReq(code=codes[i - 1])) for i in range(1, 10)}
    chain = build_chain(codes[-1], frozenset(), table.get, max_depth=3)
    assert chain.truncated
    assert len(chain.missing_courses) == 4  # three levels followed, the fourth counts itself


def test_unverified_rule_is_shown_but_not_followed_or_counted() -> None:
    table = {
        "INFO 3300": stored("INFO 3300", CourseReq(code="CS 2110"), verified=False),
        "CS 2110": stored("CS 2110", CourseReq(code="CS 1110")),
    }
    chain = build_chain("INFO 3300", frozenset(), table.get)
    assert chain.root.note == "unverified"
    assert chain.missing_courses == frozenset()
    assert isinstance(chain.root.requirement, ChainCourse)
    assert chain.root.requirement.requirement is None


def test_clause_only_branch_costs_no_course() -> None:
    poi = ReviewFlag(reason="permission of instructor", clause_id="permission-of-instructor")
    table = {"INFO 4100": stored("INFO 4100", AnyOf(items=[CourseReq(code="INFO 2950"), poi]))}
    chain = build_chain("INFO 4100", frozenset(), table.get)
    assert chain.missing_courses == frozenset()
    assert chain.clauses_on_path == (("INFO 4100", "permission-of-instructor"),)


def test_course_branch_wins_a_tie_with_a_clause_when_already_met() -> None:
    poi = ReviewFlag(reason="permission of instructor", clause_id="permission-of-instructor")
    table = {"INFO 4100": stored("INFO 4100", AnyOf(items=[CourseReq(code="INFO 2950"), poi]))}
    chain = build_chain("INFO 4100", frozenset({"INFO 2950"}), table.get)
    assert chain.clauses_on_path == ()


def test_wide_rules_hit_the_node_cap_safely() -> None:
    codes = [f"MATH {1000 + i}" for i in range(60)]
    wide = AnyOf(items=[CourseReq(code=c) for c in codes])
    table = {c: stored(c, wide) for c in codes}
    table["MATH 9999"] = stored("MATH 9999", wide)
    chain = build_chain("MATH 9999", frozenset(), table.get)
    assert chain.truncated or chain.has_cycle
    assert chain.missing_courses


def test_adapter_fits_u3_chain_builder_port_and_is_never_longer_than_reference() -> None:
    # U3 code summary section 4, step 2: U4 wires `build_chain(...).missing_courses`.
    catalog = standard_catalog()

    def rule_for(code: str) -> StoredRule | None:
        return catalog.get_rule(code, "prerequisite")

    adapter: ChainBuilder = lambda code, taken: build_chain(code, taken, rule_for).missing_courses  # noqa: E731
    reference = reference_chain(catalog)
    for taken in (frozenset(), frozenset({"CS 1110"}), frozenset({"CS 2110", "MATH 1920"})):
        for code in catalog.courses:
            ours = adapter(code, taken)
            assert ours.isdisjoint(taken)
            assert len(ours) <= len(reference(code, taken))
