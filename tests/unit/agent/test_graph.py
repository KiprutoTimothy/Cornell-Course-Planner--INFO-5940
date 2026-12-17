"""C26 Planning Graph: pure steps and the full first-plan graph (BR-PLN)."""

import asyncio

import pytest

from course_planner.agent.graph import (
    MAX_PICKED,
    after_fix,
    after_validate,
    build_proposal,
    bundle_explanation,
    check_explanation,
    needed_for,
    pick_courses,
    skills_by_code,
    template_explanation,
)
from course_planner.agent.models import TermAssignment
from course_planner.agent.services import PlanView
from course_planner.planner import (
    PlanConflict,
    PlannedCourse,
    RelaxOption,
    Violation,
    ViolationKind,
    placeable_terms,
    rank_candidates,
    validate_plan,
)
from course_planner.prereq import CourseReq, Status
from tests.support.fixture_catalog import FixtureCatalog, reference_chain
from tests.unit.agent.fakes import FakeGrounding, FakeSearch, assignments, json_reply, profile
from tests.unit.agent.scenario import (
    CATALOG,
    PICKED,
    SKILLS,
    UNDER_MINIMUM,
    VALID,
    Rig,
    explain_reply,
    scenario_profile,
    session,
)

CHAIN = reference_chain(CATALOG)
VIOLATION = Violation(kind=ViolationKind.CREDITS_UNDER, term="FA27", detail="FA27 has 0 credits")
CONFLICT = PlanConflict(
    violations=(VIOLATION,), summary="x", options=(RelaxOption(kind="credit_range"),)
)


def ranked_for(student):  # type: ignore[no-untyped-def]
    search = FakeSearch(CATALOG)
    hits = {s: search.query(s, 10, 1000, 4999) for s in student.skills}
    return rank_candidates(hits, student, CATALOG, CHAIN, 0.7)


def taken_course(code: str, skill: str = "python programming") -> PlannedCourse:
    return PlannedCourse(code=code, credits=4, credits_min=4, credits_max=4, skills=[skill])


# pick_courses -----------------------------------------------------------------------------


def test_graph_pick_courses_stops_at_credit_target_and_within_maximum() -> None:
    student = scenario_profile()
    picked = pick_courses(ranked_for(student), student, CATALOG, CHAIN)
    credits = sum(CATALOG.get_course(c).credits_min for c in picked)  # type: ignore[union-attr]
    assert picked == list(PICKED)
    terms = len(placeable_terms(student))
    assert credits == (student.credit_min + student.credit_max) * terms // 2
    assert credits <= student.credit_max * terms


def test_graph_pick_courses_skips_non_placeable_and_overlapping_courses() -> None:
    student = profile(skills=list(SKILLS), credit_min=4, credit_max=12)
    ranked = ranked_for(student)
    blocked = {r.code for r in ranked.recommendations if not r.placeable or r.overlaps_with}
    assert "CS 2112" in blocked
    assert not blocked & set(pick_courses(ranked, student, CATALOG, CHAIN))


def test_graph_pick_courses_includes_missing_chain_before_a_not_met_course() -> None:
    student = profile(
        skills=["python programming", "functional programming ocaml"], credit_min=4, credit_max=12
    )
    ranked = ranked_for(student)
    status = {r.code: r.verdict.status for r in ranked.recommendations}
    picked = pick_courses(ranked, student, CATALOG, CHAIN)
    assert status["CS 3110"] is Status.NOT_MET and "CS 3110" in picked
    assert {"CS 2110", "CS 2800"} <= set(picked[: picked.index("CS 3110")])


def test_graph_pick_courses_never_exceeds_the_picked_cap() -> None:
    student = profile(skills=list(SKILLS), credit_min=30, credit_max=30)
    assert len(pick_courses(ranked_for(student), student, CATALOG, CHAIN)) <= MAX_PICKED


# routing ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ({"violations": [], "attempts": 1}, "explain"),
        ({"violations": [VIOLATION], "attempts": 1}, "assign"),
        ({"violations": [VIOLATION], "attempts": 2}, "assign"),
        ({"violations": [VIOLATION], "attempts": 3}, "fix"),
    ],
)
def test_graph_after_validate_routes_by_attempts(state: dict, expected: str) -> None:  # type: ignore[type-arg]
    assert after_validate(state, retries=2) == expected  # type: ignore[arg-type]


def test_graph_after_validate_with_no_retries_goes_straight_to_fix() -> None:
    assert after_validate({"violations": [VIOLATION], "attempts": 1}, retries=0) == "fix"


def test_graph_after_fix_routes_conflict_and_success() -> None:
    assert after_fix({"conflict": CONFLICT}) == "conflict"
    assert after_fix({}) == "explain"


# build_proposal ---------------------------------------------------------------------------


def test_graph_build_proposal_drops_unpicked_places_missing_and_pins_fixed() -> None:
    student = scenario_profile(fixed={"CS 2110": "FA27"})
    wire = TermAssignment.model_validate(
        assignments([("CS 2800", "FA27"), ("ZZZ 9999", "SP27"), ("CS 2110", "SP27")])
    )
    plan, dropped = build_proposal(wire, PICKED[:2], student, CATALOG, {"CS 2800": ["discrete"]})
    assert dropped == ["ZZZ 9999", "CS 2110"]
    assert [c.code for c in plan.terms["FA27"]] == ["CS 2110", "CS 2800"]
    assert plan.terms["FA27"][0].fixed and not plan.terms["FA27"][1].fixed
    assert [c.code for c in plan.terms["SP27"]] == ["BTRY 3010"]
    assert plan.terms["FA27"][1].skills == ["discrete"]


def test_graph_build_proposal_ignores_duplicate_and_blocked_term_assignments() -> None:
    student = scenario_profile(unavailable_terms=["FA27"])
    wire = TermAssignment.model_validate(
        assignments([("CS 2800", "FA27"), ("BTRY 3010", "SP27"), ("BTRY 3010", "SP27")])
    )
    plan, _ = build_proposal(wire, PICKED, student, CATALOG, {})
    assert plan.codes().count("BTRY 3010") == 1
    assert plan.terms["FA27"] == []
    assert sorted(plan.codes()) == sorted(PICKED)


# explanations -----------------------------------------------------------------------------


def test_graph_check_explanation_requires_a_mapped_skill() -> None:
    grounding = FakeGrounding(CATALOG)
    course = taken_course("CS 2800", "discrete logic proofs")
    assert check_explanation("It is a good course.", course, grounding) is None
    assert check_explanation("Teaches DISCRETE Logic Proofs.", course, grounding) is not None


def test_graph_check_explanation_removes_fabricated_codes_and_keeps_real_ones() -> None:
    grounding = FakeGrounding(CATALOG)
    course = taken_course("CS 2800", "discrete logic proofs")
    text = "Builds discrete logic proofs;  like ZZZ 9999 and after CS 2110."
    result = check_explanation(text, course, grounding)
    assert result == "Builds discrete logic proofs; like and after CS 2110."
    assert grounding.fabrications == [("explain", "ZZZ 9999")]


def test_graph_template_explanation_names_skills_career_and_verdict() -> None:
    text = template_explanation(taken_course("CS 2800", "discrete logic proofs"), "Data Analyst")
    assert "CS 2800" in text and "discrete logic proofs" in text and "Data Analyst" in text
    assert "not checked" in text and len(text) <= 400


def test_graph_needed_for_names_the_courses_whose_rules_need_the_code() -> None:
    planned = ["CS 2110", "CS 2800", "CS 3110", "INFO 2950", "STSCI 2150"]
    assert needed_for("CS 2800", planned, CATALOG) == ["prerequisite for CS 3110"]
    assert needed_for("STSCI 2150", planned, CATALOG) == ["corequisite for INFO 2950"]
    assert needed_for("CS 3110", planned, CATALOG) == []


def test_graph_bundle_explanation_names_the_needing_course_and_verdict() -> None:
    course = PlannedCourse(code="STSCI 2150", credits=4, credits_min=4, credits_max=4)
    text = bundle_explanation(course, ["corequisite for INFO 2950"])
    assert (
        text
        == "STSCI 2150 is in the plan as the corequisite for INFO 2950. Prerequisites: not checked."
    )
    assert "a course in your plan" in bundle_explanation(course, [])


def test_graph_skills_by_code_maps_recommendations_to_skills() -> None:
    mapping = skills_by_code(ranked_for(scenario_profile()))
    assert "discrete logic proofs" in mapping["CS 2800"]


# full graph -------------------------------------------------------------------------------


def create(rig: Rig):  # type: ignore[no-untyped-def]
    return asyncio.run(rig.planning.create_plan(session()))


def explained(*, skill_text: str = "Builds discrete logic proofs for analysts."):  # type: ignore[no-untyped-def]
    return explain_reply(("CS 2800", skill_text), ("BTRY 3010", "A fine course."))


def test_graph_first_valid_assignment_gives_a_plan_view_with_skill_explanation() -> None:
    rig = Rig().queue(json_reply(VALID), explained())
    new, view = create(rig)
    assert isinstance(view, PlanView) and view.advisory_notice
    assert len(rig.model.calls) == 2
    assert not validate_plan(view.plan, new.profile, CATALOG)  # type: ignore[arg-type]
    found = view.plan.locate("CS 2800")
    assert found and found[1].explanation == "Builds discrete logic proofs for analysts."
    other = view.plan.locate("BTRY 3010")
    assert other and other[1].explanation.startswith("BTRY 3010 builds")
    assert new.plan == view.plan and new.picked == PICKED and new.conflict is None


def test_graph_three_invalid_assignments_then_the_fixer_makes_a_valid_plan() -> None:
    rig = Rig().queue(*[json_reply(UNDER_MINIMUM)] * 3, explained())
    new, view = create(rig)
    assigns = [c for c in rig.model.calls if "Courses to place" in str(c[-1].content)]
    assert len(assigns) == 3 and len(rig.model.calls) == 4
    assert isinstance(view, PlanView)
    assert not validate_plan(view.plan, new.profile, CATALOG)  # type: ignore[arg-type]
    assert view.changes


def test_graph_retry_prompt_carries_the_violation_details() -> None:
    rig = Rig().queue(json_reply(UNDER_MINIMUM), json_reply(VALID), explained())
    create(rig)
    second = str(rig.model.calls[1][-1].content)
    assert "FA27 has 0 credits" in second
    assert "FA27 has 0 credits" not in str(rig.model.calls[0][-1].content)


def test_graph_failing_explanation_call_falls_back_to_templates() -> None:
    rig = Rig().queue(json_reply(VALID), *[json_reply({"items": "bad"})] * 3)
    _, view = create(rig)
    assert isinstance(view, PlanView)
    for code in PICKED:
        found = view.plan.locate(code)
        assert found and found[1].explanation.startswith(f"{code} builds")


def test_graph_fabricated_code_in_assignment_is_recorded_and_dropped() -> None:
    reply = assignments([("CS 2800", "SP27"), ("BTRY 3010", "FA27"), ("ZZZ 9999", "SP27")])
    rig = Rig().queue(json_reply(reply), explained())
    _, view = create(rig)
    assert ("assign_terms", "ZZZ 9999") in rig.grounding.fabrications
    assert isinstance(view, PlanView) and "ZZZ 9999" not in view.plan.codes()


def test_graph_fabricated_code_in_explanation_is_removed_and_recorded() -> None:
    text = "Builds discrete logic proofs, unlike ZZZ 9999."
    rig = Rig().queue(json_reply(VALID), explained(skill_text=text))
    _, view = create(rig)
    assert isinstance(view, PlanView)
    assert "ZZZ 9999" not in view.plan.locate("CS 2800")[1].explanation  # type: ignore[index]
    assert ("explain", "ZZZ 9999") in rig.grounding.fabrications


def test_graph_pick_courses_brings_untaken_corequisites_with_the_course() -> None:
    student = profile(skills=["data science statistics"], credit_min=4, credit_max=12)
    picked = pick_courses(ranked_for(student), student, CATALOG, CHAIN)
    assert "INFO 2950" in picked and "STSCI 2150" in picked


def test_graph_pick_courses_skips_a_bundle_with_a_code_outside_the_catalog() -> None:
    cat = FixtureCatalog()
    cat.add("CS 1110", "Python", description="python programming")
    cat.add("INFO 2950", "Data", coreq=CourseReq(code="ZZZ 9999"), description="python data")
    student = profile(skills=["python data"], credit_min=4, credit_max=12, completed=[])
    hits = {s: FakeSearch(cat).query(s, 10, 1000, 4999) for s in student.skills}
    ranked = rank_candidates(hits, student, cat, reference_chain(cat), 0.7)
    picked = pick_courses(ranked, student, cat, reference_chain(cat))
    assert "INFO 2950" not in picked and "CS 1110" in picked


def test_graph_pick_courses_cap_scales_with_placeable_terms() -> None:
    """Live run 2026-12-17: a fixed 15-course cap left 12-credit, 4-term profiles 1 to 2
    credits above the minimum. The cap is now 5 courses per placeable term."""
    from course_planner.agent.graph import PICKED_PER_TERM

    one_term = profile(skills=list(SKILLS), graduation_term="SP27", credit_min=1, credit_max=30)
    assert len(pick_courses(ranked_for(one_term), one_term, CATALOG, CHAIN)) <= PICKED_PER_TERM
    assert MAX_PICKED == PICKED_PER_TERM * 4


def _overlap_catalog() -> FixtureCatalog:
    """STAT 4100 needs STAT 2100; STAT 2100 overlaps the taken STAT 2000 (live run, P10)."""
    from tests.support.fixture_catalog import req

    cat = FixtureCatalog()
    cat.add("STAT 2000", "Intro probability", description="probability basics")
    cat.add("STAT 2100", "Intro statistics", description="statistics basics")
    cat.add("STAT 4100", "Statistical learning", prereq=req("STAT 2100"), description="statistics")
    cat.add("DATA 4200", "Statistical computing", description="statistics computing")
    return cat.overlapping("STAT 2100", "STAT 2000")


def _overlap_ranked(cat: FixtureCatalog, student):  # type: ignore[no-untyped-def]
    hits = {"statistics": FakeSearch(cat).query("statistics", 10, 1000, 4999)}
    return rank_candidates(hits, student, cat, reference_chain(cat), 0.0)


def test_graph_pick_courses_never_bundles_a_course_that_overlaps_a_taken_one() -> None:
    cat = _overlap_catalog()
    student = profile(skills=["statistics"], completed=["STAT 2000"], credit_min=1)
    picked = pick_courses(_overlap_ranked(cat, student), student, cat, reference_chain(cat))
    assert "STAT 2100" not in picked
    assert "STAT 4100" not in picked  # its only bundle needs STAT 2100
    assert "DATA 4200" in picked


def test_graph_pick_courses_skips_excluded_courses_and_bundles_needing_them() -> None:
    cat = _overlap_catalog()
    student = profile(skills=["statistics"], completed=[], credit_min=1)
    ranked = _overlap_ranked(cat, student)
    chain = reference_chain(cat)
    assert "STAT 4100" in pick_courses(ranked, student, cat, chain)
    picked = pick_courses(ranked, student, cat, chain, frozenset({"STAT 2100"}))
    assert not {"STAT 2100", "STAT 4100"} & set(picked)


def test_graph_repick_proposal_keeps_old_terms_and_starts_new_picks_first() -> None:
    from course_planner.agent.graph import repick_proposal
    from course_planner.planner import Plan

    student = scenario_profile()
    terms = placeable_terms(student)
    old = Plan(
        terms={t: [] for t in terms}
        | {terms[1]: [taken_course("CS 2110")], terms[0]: [taken_course("CS 3110")]}
    )
    new = repick_proposal(old, ["CS 2110", "INFO 2950"], student, CATALOG, {})
    assert [c.code for c in new.terms[terms[1]]] == ["CS 2110"]
    assert [c.code for c in new.terms[terms[0]]] == ["INFO 2950"]
    assert "CS 3110" not in new.codes()
