"""MVP journeys through the U4 services with the fake chat model (Step 17, NFR-7.3).

Journey 1 (Maya, health data science) and Journey 2 (Daniel, AI product management), from
unit-of-work-story-map.md. The model is scripted; U3's validator, fixer, and editor and the U2
evaluator are real. Every displayed course must exist in the catalog (NFR-2.1).
"""

import asyncio

from course_planner.agent.services import (
    CareerService,
    PlanningService,
    PlanView,
    RevisionService,
    SessionState,
)
from course_planner.agent.skills import SkillMapper
from course_planner.planner import validate_plan
from tests.support.fixture_catalog import standard_catalog
from tests.unit.agent.fakes import (
    ScriptedChatModel,
    assignments,
    json_reply,
    make_deps,
    profile,
    reviewed,
    skills,
    text_reply,
    tool_reply,
)

SKILLS = (
    "statistics",
    "linear algebra",
    "machine learning",
    "data science",
    "probability",
    "calculus",
)
PROFILE = {
    "completed": ["CS 1110", "MATH 1920", "CS 2110"],
    "credit_min": 3,
    "credit_max": 12,
    "graduation_term": "SP28",
}
PLAN_REPLIES = [json_reply(assignments([]))] * 3 + [json_reply({"items": []})]


def _setup(reviewed_career: str | None):
    catalog = standard_catalog()
    model = ScriptedChatModel()
    deps, search, grounding = make_deps(catalog, model)
    mappings = (
        reviewed(reviewed_career, *SKILLS)
        if reviewed_career
        else reviewed("x", "a", "b", "c", "d", "e", "f", reviewed_by="PENDING REVIEW")
    )
    mapper = SkillMapper(deps.gateway, mappings, search)
    planning = PlanningService(deps)
    services = (CareerService(mapper), planning, RevisionService(deps, planning))
    return catalog, model, grounding, services


def _all_codes_real(state: SessionState, catalog) -> bool:
    assert state.plan is not None
    return all(catalog.has_course(code) for code in state.plan.codes())


def test_journey_maya_health_data_science() -> None:
    catalog, model, grounding, (career, planning, revision) = _setup("health data scientist")

    async def run() -> None:
        s = SessionState(profile=profile(**PROFILE))
        s, goal = await career.submit_goal(s, "Health Data Scientist")
        assert goal.status == "mapped" and goal.skill_map is not None
        assert goal.skill_map.source == "reviewed"
        assert model.calls == []  # reviewed career: no LLM call (BR-GOL-2)

        model.replies[:] = list(PLAN_REPLIES)
        s, view = await planning.create_plan(s)
        assert isinstance(view, PlanView)
        assert view.advisory_notice
        assert s.plan is not None and validate_plan(s.plan, s.profile, catalog) == []
        assert all(c.explanation for t in s.plan.terms.values() for c in t)
        before = {code: s.plan.locate(code)[0] for code in s.plan.codes()}

        model.replies[:] = [
            tool_reply(
                "propose_plan_change", {"action": "add", "code": "INFO 1998", "term": "FA27"}
            ),
            text_reply("I added INFO 1998 in Fall 2027."),
        ]
        s, rev = await revision.handle_message(s, "maya", "Add INFO 1998 in Fall 2027 please")
        assert rev.changed and s.plan is not None
        assert s.plan.locate("INFO 1998")[0] == "FA27"
        assert all(s.plan.locate(code)[0] == term for code, term in before.items())  # FR-7.4
        assert validate_plan(s.plan, s.profile, catalog) == []

        model.replies[:] = [
            tool_reply("explain_course", {"code": "CS 4780"}),
            text_reply("CS 4780 is there because it builds machine learning."),
        ]
        plan_before = s.plan
        s, why = await revision.handle_message(s, "maya", "Why is CS 4780 in my plan?")
        assert not why.changed and s.plan == plan_before  # US-7.2
        assert "machine learning" in why.answer

    asyncio.run(run())
    assert grounding.fabrications == []


def test_journey_daniel_ai_product_management() -> None:
    catalog, model, grounding, (career, planning, revision) = _setup(None)

    async def run() -> None:
        s = SessionState(profile=profile(**PROFILE))
        model.replies[:] = [
            json_reply({"status": "specific", "career": "AI product manager"}),
            json_reply({"skills": skills(*SKILLS)}),
        ]
        s, goal = await career.submit_goal(s, "AI product management")
        assert goal.skill_map is not None and goal.skill_map.source == "ai_generated"

        model.replies[:] = list(PLAN_REPLIES)
        s, view = await planning.create_plan(s)
        assert isinstance(view, PlanView) and _all_codes_real(s, catalog)

        model.replies[:] = [
            tool_reply("check_prerequisites", {"code": "CS 3110"}),
            text_reply("You do not meet CS 3110 yet: you need CS 2800. ECON 9999 is an option."),
        ]
        s, answer = await revision.handle_message(s, "daniel", "Can I take CS 3110?")
        assert "CS 2800" in answer.answer
        assert "ECON 9999" not in answer.answer  # grounded (FR-4.5)

        model.replies[:] = list(PLAN_REPLIES)
        s, again = await revision.handle_message(s, "daniel", "Let's start over")
        assert again.changed and _all_codes_real(s, catalog)  # FR-7.5, no agent call

    asyncio.run(run())
    assert grounding.fabrications == [("chat", "ECON 9999")]
