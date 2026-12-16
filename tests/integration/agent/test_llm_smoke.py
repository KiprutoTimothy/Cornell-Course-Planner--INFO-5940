"""Real-model smoke checks (Step 18). Excluded by default; run with Ollama running:

    uv run pytest -m llm

Set LLM_BASE_URL if Ollama is not at http://localhost:11434/v1.
"""

import asyncio
import os

import pytest

from course_planner.agent.config import AgentConfig
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.graph import GraphDeps
from course_planner.agent.models import ReviewedMappings
from course_planner.agent.services import PlanningService, RevisionService, SessionState
from course_planner.agent.skills import SkillMapper
from course_planner.planner import Plan, PlannedCourse
from tests.support.fixture_catalog import reference_chain, standard_catalog
from tests.unit.agent.fakes import FakeGrounding, FakeSearch, profile

pytestmark = pytest.mark.llm


def _gateway() -> LLMGateway:
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    return LLMGateway(AgentConfig(llm_base_url=base, llm_timeout_seconds=120))


def test_llm_structured_skill_map() -> None:
    catalog = standard_catalog()
    mapper = SkillMapper(_gateway(), ReviewedMappings(careers=()), FakeSearch(catalog))
    skill_map = asyncio.run(mapper.map_skills("data engineer", frozenset(), (1000, 4999)))
    assert skill_map.source == "ai_generated"
    assert 6 <= len(skill_map.skills) <= 12


def test_llm_goal_assessment_valid() -> None:
    catalog = standard_catalog()
    mapper = SkillMapper(_gateway(), ReviewedMappings(careers=()), FakeSearch(catalog))
    assessment = asyncio.run(mapper.assess_goal("something with computers"))
    assert assessment.status in {"specific", "vague"}


def test_llm_revision_agent_answers_with_catalog_codes_only() -> None:
    catalog = standard_catalog()
    gateway = _gateway()
    grounding = FakeGrounding(catalog)
    deps = GraphDeps(
        gateway=gateway,
        catalog=catalog,
        search=FakeSearch(catalog),
        grounding=grounding,
        chain_builder=reference_chain(catalog),
        config=gateway.config,
    )
    course = PlannedCourse(code="CS 2800", credits=4, credits_min=4, credits_max=4)
    plan = Plan(terms={"SP27": [course], "FA27": [], "SP28": [], "FA28": []})
    state = SessionState(profile=profile(skills=["discrete math"]), plan=plan)
    revision = RevisionService(deps, PlanningService(deps))
    _, view = asyncio.run(
        revision.handle_message(state, "smoke", "Do I meet the prerequisites for CS 3110?")
    )
    assert view.answer
    if view.plan is not None:
        assert all(catalog.has_course(code) for code in view.plan.codes())
