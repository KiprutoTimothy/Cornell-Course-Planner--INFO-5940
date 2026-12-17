"""Shared scenario for the U4 graph, service, and property tests (fixture catalog only)."""

from typing import Any

from course_planner.agent.graph import GraphDeps
from course_planner.agent.models import Skill, SkillMap
from course_planner.agent.services import PlanningService, RevisionService, SessionState
from tests.support.fixture_catalog import FixtureCatalog, standard_catalog
from tests.support.strategies import make_plan
from tests.unit.agent.fakes import (
    FakeGrounding,
    FakeSearch,
    ScriptedChatModel,
    assignments,
    json_reply,
    make_deps,
    profile,
)

CATALOG = standard_catalog()
SKILLS = (
    "java data structures",
    "discrete logic proofs",
    "functional programming ocaml",
    "calculus",
    "linear algebra matrices",
    "python programming",
)
"""With `scenario_profile()` the code picks `PICKED`: 12 credits, the middle of 4 to 8 x 2 terms."""

PICKED = ("CS 2800", "BTRY 3010", "CS 2110")
VALID = assignments([("CS 2800", "SP27"), ("CS 2110", "SP27"), ("BTRY 3010", "FA27")])
UNDER_MINIMUM = assignments(
    [("CS 2800", "SP27"), ("CS 2110", "SP27"), ("BTRY 3010", "SP27")]
)  # FA27 has 0 credits


def scenario_profile(**overrides: Any):  # type: ignore[no-untyped-def]
    data = {"graduation_term": "FA27", "credit_min": 4, "credit_max": 8, "skills": list(SKILLS)}
    return profile(**(data | overrides))


def skill_map() -> SkillMap:
    return SkillMap(
        career="Data Analyst",
        skills=tuple(Skill(name=n, reason="r") for n in SKILLS),
        source="reviewed",
    )


def session(**profile_overrides: Any) -> SessionState:
    return SessionState(profile=scenario_profile(**profile_overrides), skill_map=skill_map())


def planned_session(**profile_overrides: Any) -> SessionState:
    """A session holding a valid two-term plan, built directly from U3 models."""
    plan = make_plan({"SP27": ["CS 2110", "CS 2800"], "FA27": ["MATH 1920"]})
    return session(**profile_overrides).model_copy(update={"plan": plan})


def explain_reply(*texts: tuple[str, str]) -> Any:
    return json_reply({"items": [{"code": c, "text": t} for c, t in texts]})


class Rig:
    """One scripted model wired to the real graph deps and services."""

    def __init__(self, catalog: FixtureCatalog | None = None, **config: Any) -> None:
        self.model = ScriptedChatModel()
        self.deps: GraphDeps
        self.search: FakeSearch
        self.grounding: FakeGrounding
        self.deps, self.search, self.grounding = make_deps(catalog or CATALOG, self.model, **config)
        self.planning = PlanningService(self.deps)
        self.revision = RevisionService(self.deps, self.planning)

    def queue(self, *replies: Any) -> "Rig":
        self.model.replies.extend(replies)
        return self


def explained_all() -> Any:
    return explain_reply(("CS 2800", "Builds discrete logic proofs."), ("BTRY 3010", "Filler."))
