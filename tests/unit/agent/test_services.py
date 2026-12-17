"""C27 Services: profile, career, planning, revision, and health (BR-SVC, BR-GOL, BR-REV)."""

import asyncio
from typing import Any

import pytest

from course_planner.agent.errors import (
    ModelUnavailableError,
    ServiceInputError,
    StateError,
)
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import ReviewedMappings
from course_planner.agent.services import (
    CareerService,
    ConstraintsForm,
    EmbeddingMismatchError,
    GoalView,
    HealthService,
    PlanView,
    ProfileForm,
    ProfileService,
    RelaxChoice,
    SessionState,
    SkillEdit,
    SkillEditForm,
)
from course_planner.agent.skills import SkillMapper
from course_planner.planner import (
    PlanConflict,
    PlannerInputError,
    RankResult,
    RelaxOption,
    Violation,
    ViolationKind,
)
from tests.unit.agent.fakes import (
    FakeSearch,
    ScriptedChatModel,
    fake_build_checklist,
    fast_config,
    json_reply,
    make_gateway,
    reviewed,
    skills,
    text_reply,
    tool_reply,
)
from tests.unit.agent.scenario import (
    CATALOG,
    PICKED,
    SKILLS,
    VALID,
    Rig,
    explain_reply,
    explained_all,
    planned_session,
    scenario_profile,
    session,
)

FORM = ProfileForm(
    student_type="undergraduate",
    program="Information Science",
    college="CIS",
    year="junior",
    graduation_term="FA27",
    credit_min=4,
    credit_max=8,
)
AI_SIX = ("alpha one", "beta two", "gamma three", "delta four", "epsilon five", "zeta six")
VAGUE = {
    "status": "vague",
    "questions": ["Which area?", "Which industry?"],
    "suggested_careers": ["data analyst", "software engineer", "quantitative analyst"],
}


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ProfileService ---------------------------------------------------------------------------


def profile_service() -> ProfileService:
    return ProfileService(CATALOG, fake_build_checklist, frozenset({"CS", "MATH"}))


def test_services_update_profile_creates_and_keeps_other_fields() -> None:
    svc = profile_service()
    new, view = svc.update_profile(SessionState(), FORM)
    assert view.profile.graduation_term == "FA27" and new.profile == view.profile
    again, _ = svc.update_profile(
        new.model_copy(update={"profile": view.profile.model_copy(update={"interests": "ml"})}),
        FORM.model_copy(update={"credit_max": 10}),
    )
    assert again.profile.credit_max == 10 and again.profile.interests == "ml"  # type: ignore[union-attr]


def test_services_update_profile_invalid_credit_range_raises_and_keeps_state() -> None:
    before = SessionState()
    with pytest.raises(ValueError, match="Credit range"):
        profile_service().update_profile(before, FORM.model_copy(update={"credit_min": 9}))
    assert before == SessionState()


def test_services_set_courses_keeps_unknown_codes_and_dedupes() -> None:
    new, view = profile_service().set_courses(
        session(), "CS 1110, cs 2110; ZZZ 9999\nnot a code", "CS 2800, CS 1110"
    )
    assert view.completed == ("CS 1110", "CS 2110")
    assert view.in_progress == ("CS 2800",)
    assert view.unknown_codes == ("ZZZ 9999", "not a code")
    assert new.profile.unknown_codes == ["ZZZ 9999", "not a code"]  # type: ignore[union-attr]


def test_services_set_courses_without_profile_is_state_error() -> None:
    with pytest.raises(StateError):
        profile_service().set_courses(SessionState(), "CS 1110", "")


def test_services_set_constraints_normalizes_fixed_codes() -> None:
    form = ConstraintsForm(fixed={"cs 2800": "FA27"}, unavailable_terms=frozenset({"SP27"}))
    new, view = profile_service().set_constraints(session(), form)
    assert view.profile.fixed == {"CS 2800": "FA27"}
    assert new.profile.unavailable_terms == {"SP27"}  # type: ignore[union-attr]


def test_services_set_constraints_unknown_fixed_course_raises_and_keeps_state() -> None:
    before = session()
    with pytest.raises(PlannerInputError):
        profile_service().set_constraints(before, ConstraintsForm(fixed={"ZZZ 9999": "FA27"}))
    assert before == session()


def test_services_get_checklist_marks_taken_courses_satisfied() -> None:
    view = profile_service().get_checklist(session(), "CS 2110")
    assert {i.label: i.satisfied for i in view.items} == {"CS 1110": True, "CS 1112": False}


def test_services_get_checklist_for_course_without_rule_is_empty() -> None:
    assert profile_service().get_checklist(session(), "CS 1110").items == ()


def test_services_confirm_prerequisites_records_and_lists_confirmed() -> None:
    svc = profile_service()
    base = session(completed=[])
    assert svc.get_checklist(base, "CS 2110").items[0].satisfied is False
    new, view = svc.confirm_prerequisites(base, "CS 2110", ["CS 1110"], [])
    assert view.verdicts["CS 2110"].status.value == "Met"
    assert svc.list_confirmed(new).codes == ("CS 1110",)
    undone, _ = svc.confirm_prerequisites(new, "CS 2110", [], ["CS 1110"])
    assert svc.list_confirmed(undone).codes == ()


def test_services_confirm_prerequisites_revalidates_plan_and_keeps_placements() -> None:
    svc = profile_service()
    new, view = svc.confirm_prerequisites(planned_session(), "CS 2110", ["CS 1112"], [])
    assert view.plan is not None and view.plan.codes() == planned_session().plan.codes()  # type: ignore[union-attr]
    assert new.plan == view.plan


# CareerService ----------------------------------------------------------------------------


def career_service(model: ScriptedChatModel, mappings: ReviewedMappings | None = None):  # type: ignore[no-untyped-def]
    mapper = SkillMapper(
        make_gateway(model), mappings or reviewed("Data Analyst", *SKILLS), FakeSearch(CATALOG)
    )
    return CareerService(mapper)


def test_services_submit_goal_specific_reviewed_maps_without_llm_and_mirrors_skills() -> None:
    model = ScriptedChatModel()
    new, view = run(career_service(model).submit_goal(session(skills=[]), "data analyst"))
    assert view.status == "mapped" and view.skill_map.source == "reviewed"  # type: ignore[union-attr]
    assert new.profile.skills == list(SKILLS) and new.skill_map == view.skill_map  # type: ignore[union-attr]
    assert model.calls == []


def test_services_submit_goal_vague_asks_follow_up_and_stores_goal_state() -> None:
    model = ScriptedChatModel(replies=[json_reply(VAGUE)])
    new, view = run(career_service(model).submit_goal(session(), "something with data"))
    assert isinstance(view, GoalView) and view.status == "follow_up" and view.round == 1
    assert len(view.questions) == 2 and len(view.suggested_careers) == 3
    assert new.goal is not None and new.goal.rounds == 0 and new.skill_map == session().skill_map


def test_services_submit_goal_three_answers_gives_broad_ai_generated_map() -> None:
    model = ScriptedChatModel(replies=[json_reply(VAGUE), json_reply({"skills": skills(*AI_SIX)})])
    answers = ["data", "health", "no code"]
    new, view = run(career_service(model).submit_goal(session(), "something broad", answers))
    assert view.status == "mapped" and view.skill_map.broad_goal  # type: ignore[union-attr]
    assert view.skill_map.source == "ai_generated"  # type: ignore[union-attr]
    assert new.profile.skills == list(AI_SIX)  # type: ignore[union-attr]


def test_services_submit_goal_two_answers_still_asks_a_follow_up() -> None:
    model = ScriptedChatModel(replies=[json_reply(VAGUE)])
    _, view = run(career_service(model).submit_goal(session(), "something broad", ["a1x", "b2x"]))
    assert view.status == "follow_up" and view.round == 3


@pytest.mark.parametrize(
    ("goal", "answers"), [("ab", []), ("x" * 201, []), ("data", ["a1x"] * 4), ("data", ["ab"])]
)
def test_services_submit_goal_rejects_bad_input_without_llm_call(
    goal: str, answers: list[str]
) -> None:
    model = ScriptedChatModel()
    before = session()
    with pytest.raises(ServiceInputError):
        run(career_service(model).submit_goal(before, goal, answers))
    assert model.calls == [] and before == session()


def test_services_submit_goal_without_profile_is_state_error() -> None:
    with pytest.raises(StateError):
        run(career_service(ScriptedChatModel()).submit_goal(SessionState(), "data analyst"))


def test_services_edit_skills_replaces_skills_and_marks_covered() -> None:
    svc = career_service(ScriptedChatModel())
    form = SkillEditForm(
        skills=(
            SkillEdit(name="Python Programming"),
            SkillEdit(name="python programming!"),
            SkillEdit(name="  "),
            SkillEdit(name="calculus", reason="math"),
        )
    )
    new, view = svc.edit_skills(session(), form)
    assert [s.name for s in view.skills] == ["Python Programming", "calculus"]
    assert view.skills[0].covered and new.profile.skills == ["Python Programming", "calculus"]  # type: ignore[union-attr]
    assert new.plan == session().plan


@pytest.mark.parametrize("count", [0, 16])
def test_services_edit_skills_limits(count: int) -> None:
    form = SkillEditForm(skills=tuple(SkillEdit(name=f"skill {chr(97 + i)}") for i in range(count)))
    before = session()
    with pytest.raises(ServiceInputError):
        career_service(ScriptedChatModel()).edit_skills(before, form)
    assert before == session()


def test_services_edit_skills_accepts_the_limits() -> None:
    svc = career_service(ScriptedChatModel())
    for count in (1, 15):
        form = SkillEditForm(
            skills=tuple(SkillEdit(name=f"skill {chr(97 + i)}") for i in range(count))
        )
        _, view = svc.edit_skills(session(), form)
        assert len(view.skills) == count


def test_services_edit_skills_before_mapping_is_input_error() -> None:
    state = SessionState(profile=scenario_profile())
    with pytest.raises(ServiceInputError):
        career_service(ScriptedChatModel()).edit_skills(
            state, SkillEditForm(skills=(SkillEdit(name="sql"),))
        )


def test_services_compare_leaves_session_unchanged() -> None:
    model = ScriptedChatModel(
        replies=[
            json_reply({"status": "specific", "career": "ML Engineer"}),
            json_reply({"skills": skills(*AI_SIX)}),
        ]
    )
    before = session()
    view = run(career_service(model).compare(before, ["data analyst", "ml engineer"]))
    assert len(view.comparison.maps) == 2 and before == session()


# PlanningService --------------------------------------------------------------------------


def conflict_state() -> SessionState:
    conflict = PlanConflict(
        violations=(Violation(kind=ViolationKind.CREDITS_UNDER, term="FA27", detail="low"),),
        summary="Not enough credits fit.",
        options=(RelaxOption(kind="credit_range", credit_min=2, credit_max=8),),
    )
    return session().model_copy(
        update={"conflict": conflict, "ranked": RankResult(), "picked": PICKED}
    )


def test_services_resolve_conflict_applies_option_and_clears_conflict() -> None:
    rig = Rig().queue(json_reply(VALID), explain_reply())
    new, view = run(rig.planning.resolve_conflict(conflict_state(), RelaxChoice(option=0)))
    assert isinstance(view, PlanView) and new.conflict is None and new.plan == view.plan
    assert new.profile.credit_min == 2  # type: ignore[union-attr]
    assert sorted(view.plan.codes()) == sorted(PICKED)


def test_services_resolve_conflict_invalid_option_index_is_input_error() -> None:
    before = conflict_state()
    rig = Rig()
    with pytest.raises(ServiceInputError):
        run(rig.planning.resolve_conflict(before, RelaxChoice(option=1)))
    assert before == conflict_state() and rig.model.calls == []


def test_services_resolve_conflict_without_open_conflict_is_state_error() -> None:
    with pytest.raises(StateError):
        run(Rig().planning.resolve_conflict(session(), RelaxChoice(option=0)))


def test_services_create_plan_state_errors() -> None:
    rig = Rig()
    with pytest.raises(StateError):
        run(rig.planning.create_plan(SessionState()))
    with pytest.raises(StateError):
        run(rig.planning.create_plan(SessionState(profile=scenario_profile())))
    with pytest.raises(StateError):
        run(rig.planning.create_plan(session(skills=[])))
    assert rig.model.calls == []


def test_services_create_plan_model_failure_leaves_session_unchanged() -> None:
    rig = Rig().queue(*[ConnectionError("down")] * 3)
    before = session()
    with pytest.raises(ModelUnavailableError):
        run(rig.planning.create_plan(before))
    assert before == session()


def test_services_prerequisite_chain_and_verdicts() -> None:
    planning = Rig().planning
    assert planning.prerequisite_chain(session(), "cs 4780").missing == (
        "CS 2110",
        "MATH 1920",
        "MATH 2940",
    )
    with pytest.raises(ServiceInputError):
        planning.prerequisite_chain(session(), "ZZZ 9999")
    verdicts = planning.verdicts_for(session(), ["CS 2110", "ZZZ 9999", "bad"])
    assert list(verdicts) == ["CS 2110"] and verdicts["CS 2110"].status.value == "Met"


# RevisionService --------------------------------------------------------------------------

MOVE = {"action": "move", "code": "CS 2800", "term": "FA27"}


def revise(rig: Rig, state: SessionState, text: str):  # type: ignore[no-untyped-def]
    return run(rig.revision.handle_message(state, "s1", text))


def test_services_revision_why_question_answers_and_leaves_state_unchanged() -> None:
    rig = Rig().queue(text_reply("CS 2800 builds discrete logic proofs."))
    before = planned_session()
    new, view = revise(rig, before, "Why is CS 2800 in my plan?")
    assert new == before and not view.changed and view.answer.startswith("CS 2800 builds")


def test_services_revision_move_applies_and_keeps_other_placements() -> None:  # FR-7.4
    rig = Rig().queue(tool_reply("propose_plan_change", MOVE), text_reply("Moved CS 2800."))
    before = planned_session()
    new, view = revise(rig, before, "Move CS 2800 to fall 2027")
    assert view.changed and view.answer == "Moved CS 2800."
    after = {c: t for t in new.plan.terms for c in [x.code for x in new.plan.terms[t]]}  # type: ignore[union-attr]
    assert after == {"CS 2110": "SP27", "CS 2800": "FA27", "MATH 1920": "FA27"} | {}
    assert before.plan.locate("CS 2800")[0] == "SP27"  # type: ignore[union-attr, index]


def test_services_revision_two_proposals_in_one_turn_apply_nothing() -> None:
    rig = Rig().queue(
        tool_reply("propose_plan_change", MOVE),
        tool_reply("propose_plan_change", {"action": "remove", "code": "MATH 1920"}),
        text_reply("Done both."),
    )
    before = planned_session()
    new, view = revise(rig, before, "Move CS 2800 and drop MATH 1920")
    assert new == before and not view.changed
    assert "one change at a time" in view.answer


def test_services_revision_profile_change_with_quote_in_message_is_applied() -> None:
    args = {"field": "credit_max", "value": 10, "quote": "AT MOST  10 credits"}
    rig = Rig().queue(tool_reply("propose_profile_change", args), text_reply("Updated."))
    new, view = revise(rig, planned_session(), "I can take at most 10 credits a term")
    assert view.changed and not view.needs_confirmation
    assert new.profile.credit_max == 10 and new.pending_profile_change is None  # type: ignore[union-attr]


def test_services_revision_profile_change_without_quote_is_pending_then_confirmed() -> None:
    args = {"field": "credit_max", "value": 10, "quote": "ten credits please"}
    rig = Rig().queue(tool_reply("propose_profile_change", args), text_reply("ok"))
    before = planned_session()
    pending, view = revise(rig, before, "I feel like a heavier load would be fine")
    assert view.needs_confirmation and not view.changed
    assert pending.profile == before.profile and pending.pending_profile_change is not None
    done, applied = rig.revision.confirm_profile_change(pending, accept=True)
    assert applied.changed and done.profile.credit_max == 10  # type: ignore[union-attr]
    assert done.pending_profile_change is None


def test_services_revision_confirm_reject_clears_pending_and_changes_nothing() -> None:
    args = {"field": "credit_max", "value": 10, "quote": "ten credits please"}
    rig = Rig().queue(tool_reply("propose_profile_change", args), text_reply("ok"))
    pending, _ = revise(rig, planned_session(), "heavier load would be fine")
    done, view = rig.revision.confirm_profile_change(pending, accept=False)
    assert done.pending_profile_change is None and done.profile == pending.profile
    assert not view.changed


def test_services_revision_confirm_without_pending_is_state_error() -> None:
    with pytest.raises(StateError):
        Rig().revision.confirm_profile_change(planned_session(), accept=True)


@pytest.mark.parametrize("phrase", ["Please START OVER", "let's  redo the whole plan now"])
def test_services_revision_start_over_phrase_replans_without_calling_the_agent(
    phrase: str,
) -> None:
    rig = Rig().queue(json_reply(VALID), explained_all())
    new, view = revise(rig, planned_session(), phrase)
    assert view.changed and "from scratch" in view.answer
    assert sorted(new.plan.codes()) == sorted(PICKED)  # type: ignore[union-attr]
    assert len(rig.model.calls) == 2
    assert all(
        "Courses to place" in str(c[-1].content) or "Career" in str(c[-1].content)
        for c in rig.model.calls
    )


def test_services_revision_request_replan_tool_reruns_planning() -> None:
    rig = Rig().queue(tool_reply("request_replan", {}), text_reply("ok"))
    rig.queue(json_reply(VALID), explained_all())
    new, view = revise(rig, planned_session(), "Can you rethink everything?")
    assert view.changed and sorted(new.plan.codes()) == sorted(PICKED)  # type: ignore[union-attr]


def test_services_revision_answer_with_fabricated_code_is_grounded() -> None:
    rig = Rig().queue(text_reply("Try ZZZ 9999 or CS 2110."))
    _, view = revise(rig, planned_session(), "What else could I take?")
    assert "ZZZ 9999" not in view.answer and "CS 2110" in view.answer
    assert ("chat", "ZZZ 9999") in rig.grounding.fabrications


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
def test_services_revision_message_length_is_enforced_before_any_llm_call(text: str) -> None:
    rig = Rig()
    before = planned_session()
    with pytest.raises(ServiceInputError):
        revise(rig, before, text)
    assert rig.model.calls == [] and before == planned_session()


def test_services_revision_without_profile_is_state_error() -> None:
    with pytest.raises(StateError):
        revise(Rig(), SessionState(), "hello")


def test_services_revision_model_failure_leaves_session_unchanged() -> None:
    rig = Rig().queue(*[ConnectionError("down")] * 3)
    before = planned_session()
    with pytest.raises(ModelUnavailableError):
        revise(rig, before, "move CS 2800")
    assert before == planned_session()


def test_services_revision_plan_change_without_plan_says_so() -> None:
    rig = Rig().queue(tool_reply("propose_plan_change", MOVE), text_reply("ok"))
    new, view = revise(rig, session(), "Move CS 2800 to fall 2027")
    assert new == session() and "no plan" in view.answer.lower()


def test_services_revision_invalid_plan_change_is_explained_and_state_kept() -> None:
    bad = {"action": "move", "code": "CS 3110", "term": "FA27"}
    rig = Rig().queue(tool_reply("propose_plan_change", bad), text_reply("ok"))
    before = planned_session()
    new, view = revise(rig, before, "Move CS 3110 to fall 2027")
    assert new == before and not view.changed


def test_services_revision_conversation_persists_within_a_session() -> None:
    rig = Rig().queue(text_reply("a"), text_reply("b"))
    state = planned_session()
    revise(rig, state, "first question")
    revise(rig, state, "second question")
    assert len(rig.model.calls[-1]) == 4


def test_services_revision_end_session_drops_the_conversation() -> None:
    rig = Rig().queue(text_reply("a"), text_reply("b"))
    state = planned_session()
    revise(rig, state, "first question")
    rig.revision.end_session("s1")
    revise(rig, state, "second question")
    assert len(rig.model.calls[-1]) == 2


# HealthService ----------------------------------------------------------------------------


def health(model: ScriptedChatModel, matches: bool = True) -> tuple[HealthService, LLMGateway]:
    gateway = make_gateway(model)
    return HealthService(gateway, {"catalog": lambda: True}, lambda: matches), gateway


def test_services_health_shallow_needs_no_model() -> None:
    model = ScriptedChatModel()
    assert health(model)[0].shallow() == {"status": "ok"} and model.calls == []


def test_services_health_deep_ok_after_warm_up() -> None:
    service, gateway = health(ScriptedChatModel(replies=[text_reply("pong")] * 2))
    first = run(service.deep())
    assert first.model == "ok" and first.ok and gateway.warm
    assert run(service.deep()).model == "ok"


def test_services_health_deep_warming_up_when_first_ping_fails() -> None:
    service, _ = health(ScriptedChatModel(replies=[ConnectionError("x")] * 3))
    result = run(service.deep())
    assert result.model == "warming_up" and not result.ok


def test_services_health_deep_unreachable_after_warm_up() -> None:
    service, gateway = health(ScriptedChatModel(replies=[ConnectionError("x")] * 3))
    gateway.warm = True
    assert run(service.deep()).model == "unreachable"


def test_services_health_deep_circuit_open_when_breaker_is_open() -> None:
    model = ScriptedChatModel()
    service, gateway = health(model)
    for _ in range(fast_config().breaker_failure_threshold):
        gateway.breaker.record_failure()
    result = run(service.deep())
    assert result.model == "circuit_open" and model.calls == []


def test_services_health_deep_reports_failing_checks() -> None:
    gateway = make_gateway(ScriptedChatModel(replies=[text_reply("pong")]))
    service = HealthService(gateway, {"sqlite": lambda: False}, lambda: True)
    result = run(service.deep())
    assert result.model == "ok" and result.checks == {"sqlite": False} and not result.ok


def test_services_health_startup_check_raises_on_embedding_mismatch() -> None:
    health(ScriptedChatModel(), matches=True)[0].startup_check()
    with pytest.raises(EmbeddingMismatchError):
        health(ScriptedChatModel(), matches=False)[0].startup_check()
