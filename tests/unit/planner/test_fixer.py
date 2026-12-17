"""C18 Plan Fixer: example-based tests (US-6.1, US-6.3, Q1:A, Q7:A, Q9:A, Q10:A)."""

from course_planner.planner import fix_plan, validate_plan
from course_planner.planner.models import Plan, StudentProfile
from tests.support.strategies import CATALOG, make_plan, make_profile, placement

FULL = {"SP27": ["CS 1110"], "FA27": ["MATH 1920"], "SP28": ["STSCI 2150"], "FA28": ["INFO 1998"]}


def run(plan: Plan, profile: StudentProfile, **kw: object):  # type: ignore[no-untyped-def]
    return fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG, **kw)


def test_fixer_returns_valid_plan_unchanged() -> None:  # BR-FIX-6
    plan, profile = make_plan(FULL), make_profile()
    result = run(plan, profile)
    assert result.plan == plan and result.changes == ()


def test_fixer_moves_course_after_its_prerequisite() -> None:  # US-6.1
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2110"]})
    result = run(plan, make_profile())
    assert result.plan is not None
    assert placement(result.plan)["CS 2110"][0] == "FA27"
    assert [n.action for n in result.changes] == ["moved"]
    assert validate_plan(result.plan, make_profile(), CATALOG) == []


def test_fixer_keeps_unaffected_courses_in_place() -> None:  # BR-FIX-5
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2110"]})
    result = run(plan, make_profile())
    assert result.plan is not None
    after = placement(result.plan)
    for code in ("CS 1110", "MATH 1920", "STSCI 2150", "INFO 1998"):
        assert after[code] == placement(plan)[code]


def test_fixer_moves_course_out_of_blocked_term() -> None:  # US-1.3
    profile = make_profile(unavailable_terms=frozenset({"FA27"}))
    plan = make_plan({**FULL, "FA27": ["MATH 1920"]})
    result = run(plan, profile)
    assert result.plan is not None
    assert result.plan.terms["FA27"] == []


def test_fixer_moves_fall_only_course_to_fall() -> None:  # US-6.2
    plan = make_plan({**FULL, "SP28": ["STSCI 2150", "ORIE 3500"]})
    result = run(plan, make_profile())
    assert result.plan is not None
    assert placement(result.plan)["ORIE 3500"][0] in ("FA27", "FA28")


def test_fixer_never_moves_pinned_course() -> None:  # BR-PIN-3
    profile = make_profile(fixed={"MATH 2940": "SP27"}, completed=["MATH 1920"], credit_max=8)
    plan = make_plan(
        {
            "SP27": ["MATH 2940", "CS 1110", "INFO 1998"],
            "FA27": ["STSCI 2150"],
            "SP28": ["CS 2800"],
            "FA28": ["BTRY 3010"],
        }
    )
    result = run(plan, profile)
    assert result.plan is not None
    assert placement(result.plan)["MATH 2940"][0] == "SP27"


def test_fixer_places_missing_pinned_course() -> None:
    profile = make_profile(fixed={"STSCI 2150": "SP28"})
    plan = make_plan({**FULL, "SP28": []})
    result = run(plan, profile)
    assert result.plan is not None
    assert placement(result.plan)["STSCI 2150"][0] == "SP28"
    assert "placed_fixed" in [n.action for n in result.changes]


def test_fixer_pinned_course_breaking_rule_is_conflict_with_move_option() -> None:  # Q7:A
    profile = make_profile(fixed={"ORIE 3500": "SP28"})
    plan = make_plan({**FULL, "SP28": ["ORIE 3500"]})
    result = run(plan, profile)
    assert result.plan is None and result.conflict is not None
    kinds = {o.kind for o in result.conflict.options}
    assert "move_fixed_course" in kinds
    assert "ORIE 3500" in result.conflict.courses


def test_fixer_credits_over_max_is_conflict_with_credit_option() -> None:  # US-6.3
    profile = make_profile(credit_min=1, credit_max=4)
    plan = make_plan(
        {
            "SP27": ["CS 1110", "MATH 1920"],
            "FA27": ["STSCI 2150", "CS 2800"],
            "SP28": ["CS 2110", "INFO 1998"],
            "FA28": ["CS 3110", "ORIE 3500"],
        }
    )
    result = run(plan, profile)
    assert result.plan is None and result.conflict is not None
    kinds = [o.kind for o in result.conflict.options]
    assert "credit_range" in kinds and "number_of_courses" in kinds
    assert "add_semester" not in kinds  # already at the 4-term limit


def test_fixer_offers_add_semester_only_when_a_term_is_free() -> None:  # Q9:A
    profile = make_profile(graduation_term="FA27", credit_max=4)
    plan = make_plan({"SP27": ["CS 1110", "MATH 1920"], "FA27": ["STSCI 2150", "INFO 1998"]})
    result = run(plan, profile)
    assert result.conflict is not None
    add = [o for o in result.conflict.options if o.kind == "add_semester"]
    assert add and add[0].term == "SP28"


def test_fixer_never_drops_a_chosen_course() -> None:  # Q1:A
    profile = make_profile(credit_max=4)
    plan = make_plan(
        {
            "SP27": ["CS 1110", "MATH 1920"],
            "FA27": ["STSCI 2150"],
            "SP28": ["INFO 1998"],
            "FA28": ["CS 2800"],
        }
    )
    result = run(plan, profile)
    if result.plan is not None:
        assert set(result.plan.codes()) == set(plan.codes())
    else:
        assert result.conflict is not None and result.conflict.unplaced


def test_fixer_removes_duplicates_taken_and_unknown_codes() -> None:  # BR-FIX-2
    plan = make_plan(
        {
            **FULL,
            "SP27": ["CS 1110", "ZZZ 9999"],
            "FA27": ["MATH 1920", "CS 1110"],
            "SP28": ["STSCI 2150", "CS 2800"],
        }
    )
    profile = make_profile(completed=["CS 2800"])
    result = run(plan, profile)
    assert result.plan is not None
    actions = sorted(n.action for n in result.changes)
    assert actions == ["removed_duplicate", "removed_taken", "removed_unknown"]


def test_fixer_adjusts_out_of_range_credits() -> None:
    plan = make_plan(FULL)
    bad = plan.terms["SP27"][0].model_copy(update={"credits": 9})
    plan = Plan(terms={**plan.terms, "SP27": [bad]})
    result = run(plan, make_profile())
    assert result.plan is not None
    assert result.plan.terms["SP27"][0].credits == 4


def test_fixer_fills_term_under_minimum() -> None:  # Q2:A
    profile = make_profile(credit_min=4, credit_max=8)
    plan = make_plan(
        {"SP27": ["CS 1110", "MATH 1920"], "FA27": ["STSCI 2150"], "SP28": [], "FA28": ["CS 2800"]}
    )
    result = run(plan, profile)
    assert result.plan is not None
    assert validate_plan(result.plan, profile, CATALOG) == []


def test_fixer_protected_course_is_not_moved() -> None:  # Q10:A
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2110"]})
    result = run(plan, make_profile(), protected=frozenset({"CS 2110"}))
    assert result.plan is None and result.conflict is not None
    assert "CS 2110" not in [
        o for opt in result.conflict.options for o in opt.courses if opt.kind == "number_of_courses"
    ]


def test_fixer_no_placeable_terms_is_conflict() -> None:
    profile = make_profile(graduation_term="SP27", unavailable_terms=frozenset({"SP27"}))
    result = run(make_plan({"SP27": ["CS 1110"]}), profile)
    assert result.plan is None and result.conflict is not None
    assert any(o.kind == "add_semester" for o in result.conflict.options)


def test_fixer_uses_rank_order_only_for_ties() -> None:
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2110", "CS 2800"]})
    a = run(plan, make_profile(), rank_order=["CS 2110", "CS 2800"])
    b = run(plan, make_profile(), rank_order=["CS 2800", "CS 2110"])
    assert a.plan is not None and b.plan is not None
    assert validate_plan(a.plan, make_profile(), CATALOG) == []
    assert validate_plan(b.plan, make_profile(), CATALOG) == []


def test_fixer_places_single_term_type_courses_before_flexible_ones() -> None:
    """Live run 2026-12-17: flexible courses filled spring terms first and fall terms stayed
    short. Attempt 3 places spring-only courses first, so the flexible ones go to fall."""
    from course_planner.planner import fix_plan, validate_plan
    from tests.support.fixture_catalog import SPRING, FixtureCatalog
    from tests.support.strategies import make_plan, make_profile

    catalog = FixtureCatalog()
    flexible = [f"CS {3001 + i}" for i in range(4)]  # sorts first: placed first by default
    spring_only = [f"INFO {3001 + i}" for i in range(6)]
    for code in flexible:
        catalog.add(code, code)
    for code in spring_only:
        catalog.add(code, code, history=SPRING)
    profile = make_profile(credit_min=8, credit_max=12)
    plan = make_plan({"SP27": flexible + spring_only, "FA27": [], "SP28": [], "FA28": []}, catalog)

    result = fix_plan(plan, validate_plan(plan, profile, catalog), profile, catalog)

    assert result.plan is not None, result.conflict
    assert validate_plan(result.plan, profile, catalog) == []
    assert sorted(result.plan.codes()) == sorted(flexible + spring_only)  # nothing dropped
