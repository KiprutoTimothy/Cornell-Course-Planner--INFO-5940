"""C25 Agent Tools: read-only, clamped inputs, proposals as artifacts (SEC-P-3, LLM06)."""

from typing import Any

import pytest
from langchain_core.messages import ToolMessage

from course_planner.agent.models import RevisionProposal
from course_planner.agent.tools import ToolContext, make_tools, normalize_code
from course_planner.planner import Plan, PlanChange, ProfileChange
from tests.support.fixture_catalog import reference_chain, standard_catalog
from tests.support.strategies import make_plan
from tests.unit.agent.fakes import FakeSearch, profile

CATALOG = standard_catalog()
PLAN = make_plan(
    {"SP27": ["CS 2110"], "FA27": ["MATH 1920"], "SP28": ["STSCI 2150"], "FA28": ["ORIE 3500"]}
)


class RecordingSearch:
    def __init__(self) -> None:
        self.inner = FakeSearch(CATALOG)
        self.calls: list[tuple[int, int, int]] = []

    def query(self, text: str, top_k: int, min_level: int, max_level: int):  # type: ignore[no-untyped-def]
        self.calls.append((top_k, min_level, max_level))
        return self.inner.query(text, top_k, min_level, max_level)


def context(plan: Plan | None = PLAN, search: Any = None) -> ToolContext:
    return ToolContext(
        catalog=CATALOG,
        search=search or FakeSearch(CATALOG),
        chain_builder=reference_chain(CATALOG),
        profile=profile(),
        plan=plan,
        min_level=1000,
        max_level=4999,
    )


def tools(ctx: ToolContext | None = None) -> dict[str, Any]:
    return {t.name: t for t in make_tools(ctx or context())}


def call(name: str, args: dict[str, Any], ctx: ToolContext | None = None) -> ToolMessage:
    return tools(ctx)[name].invoke({"type": "tool_call", "id": "1", "name": name, "args": args})


def test_tools_factory_builds_the_nine_tools() -> None:
    assert sorted(tools()) == sorted(
        [
            "search_courses",
            "get_course",
            "check_prerequisites",
            "get_prerequisite_chain",
            "validate_current_plan",
            "explain_course",
            "propose_plan_change",
            "propose_profile_change",
            "request_replan",
        ]
    )


@pytest.mark.parametrize(("limit", "expected"), [(500, 15), (0, 1), (-3, 1), (8, 8)])
def test_tools_search_clamps_limit(limit: int, expected: int) -> None:
    search = RecordingSearch()
    tools(context(search=search))["search_courses"].invoke({"skill": "python", "limit": limit})
    assert search.calls[0][0] == expected


def test_tools_search_uses_the_session_level_range_and_returns_known_courses() -> None:
    search = RecordingSearch()
    hits = tools(context(search=search))["search_courses"].invoke({"skill": "python programming"})
    assert search.calls[0][1:] == (1000, 4999)
    assert hits and all(CATALOG.has_course(h["code"]) for h in hits)


def test_tools_search_truncates_long_skill_text() -> None:
    search = FakeSearch(CATALOG)
    tools(context(search=search))["search_courses"].invoke({"skill": "python " * 100})
    assert len(search.queries[0]) == 200


def test_tools_get_course_returns_catalog_facts() -> None:
    result = tools()["get_course"].invoke({"code": " cs  2110 "})
    assert result["code"] == "CS 2110" and result["credits"] == "4-4"
    assert result["offered"] == CATALOG.offering_terms("CS 2110")


@pytest.mark.parametrize("code", ["ZZZ 9999", "nonsense", "", "CS 2110; DROP TABLE"])
def test_tools_get_course_unknown_returns_error(code: str) -> None:
    assert tools()["get_course"].invoke({"code": code}) == {"error": "not in catalog"}


def test_tools_check_prerequisites_met_when_prereq_completed() -> None:
    result = tools()["check_prerequisites"].invoke({"code": "CS 2110"})
    assert result["status"] == "Met" and result["missing"] == []


def test_tools_check_prerequisites_not_met_lists_missing() -> None:
    result = tools()["check_prerequisites"].invoke({"code": "CS 3110"})
    assert result["status"] == "Not met"
    assert {"CS 2110", "CS 2800"} <= set(result["missing"])


def test_tools_check_prerequisites_unknown_course_is_error() -> None:
    assert tools()["check_prerequisites"].invoke({"code": "ZZZ 9999"}) == {
        "error": "not in catalog"
    }


def test_tools_prerequisite_chain_lists_the_whole_missing_chain() -> None:
    result = tools()["get_prerequisite_chain"].invoke({"code": "CS 4780"})
    assert result["missing"] == ["CS 2110", "MATH 1920", "MATH 2940"]


def test_tools_prerequisite_chain_unknown_course_is_error() -> None:
    assert tools()["get_prerequisite_chain"].invoke({"code": "ZZZ 9999"}) == {
        "error": "not in catalog"
    }


def test_tools_validate_current_plan_valid_plan_is_empty() -> None:
    assert tools()["validate_current_plan"].invoke({}) == []


def test_tools_validate_current_plan_reports_violations() -> None:
    layout = {
        "SP27": ["CS 1110"],
        "FA27": ["MATH 1920"],
        "SP28": ["STSCI 2150"],
        "FA28": ["ORIE 3500"],
    }
    result = tools(context(make_plan(layout)))["validate_current_plan"].invoke({})
    assert [(v["kind"], v["course"]) for v in result] == [("already_taken", "CS 1110")]


def test_tools_validate_current_plan_without_plan_is_empty() -> None:
    assert tools(context(None))["validate_current_plan"].invoke({}) == []


def test_tools_explain_course_returns_term_and_stored_explanation() -> None:
    plan = PLAN.model_copy(
        update={
            "terms": {
                "SP27": [
                    PLAN.terms["SP27"][0].model_copy(
                        update={"skills": ["java"], "explanation": "Builds java."}
                    )
                ],
                "FA27": PLAN.terms["FA27"],
            }
        }
    )
    result = tools(context(plan))["explain_course"].invoke({"code": "cs 2110"})
    assert result == {
        "code": "CS 2110",
        "term": "SP27",
        "skills": ["java"],
        "explanation": "Builds java.",
    }


@pytest.mark.parametrize("code", ["CS 3110", "junk"])
def test_tools_explain_course_not_in_plan_is_error(code: str) -> None:
    assert tools()["explain_course"].invoke({"code": code}) == {"error": "not in the plan"}


def test_tools_propose_plan_change_returns_proposal_artifact() -> None:
    message = call("propose_plan_change", {"action": "move", "code": "cs 2110", "term": "fa27"})
    assert message.artifact == RevisionProposal(
        kind="plan", plan_change=PlanChange(action="move", code="CS 2110", term="FA27")
    )


@pytest.mark.parametrize(
    "args",
    [
        {"action": "move", "code": "CS 2110"},
        {"action": "teleport", "code": "CS 2110", "term": "FA27"},
        {"action": "move", "code": "not a code", "term": "FA27"},
    ],
)
def test_tools_propose_plan_change_invalid_returns_none_artifact(args: dict[str, Any]) -> None:
    message = call("propose_plan_change", args)
    assert message.artifact is None
    assert "invalid change" in message.content


def test_tools_propose_profile_change_returns_proposal_with_quote() -> None:
    message = call(
        "propose_profile_change",
        {"field": "credit_max", "value": 15, "quote": "I can take 15 credits"},
    )
    assert message.artifact == RevisionProposal(
        kind="profile",
        profile_change=ProfileChange(field="credit_max", value=15),
        quote="I can take 15 credits",
    )


def test_tools_propose_profile_change_invalid_field_returns_none_artifact() -> None:
    message = call("propose_profile_change", {"field": "password", "quote": "q"})
    assert message.artifact is None


def test_tools_request_replan_returns_replan_proposal() -> None:
    assert call("request_replan", {}).artifact == RevisionProposal(kind="replan")


def test_tools_never_change_the_session_profile_or_plan() -> None:
    ctx = context()
    before = (ctx.profile.model_copy(deep=True), ctx.plan.model_copy(deep=True))
    calls = {
        "search_courses": {"skill": "python"},
        "get_course": {"code": "CS 2110"},
        "check_prerequisites": {"code": "CS 2110"},
        "get_prerequisite_chain": {"code": "CS 4780"},
        "validate_current_plan": {},
        "explain_course": {"code": "CS 2110"},
        "propose_plan_change": {"action": "remove", "code": "CS 2110"},
        "propose_profile_change": {"field": "credit_max", "value": 9, "quote": "credits"},
        "request_replan": {},
    }
    for name, args in calls.items():
        call(name, args, ctx)
    assert (ctx.profile, ctx.plan) == before


def test_tools_normalize_code() -> None:
    assert normalize_code(" cs   2110 ") == "CS 2110"
    assert normalize_code("2110 CS") is None
