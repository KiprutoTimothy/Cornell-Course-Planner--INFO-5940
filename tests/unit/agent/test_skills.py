"""C23 Skill Mapper (BR-GOL, BR-SKL, BR-CMP)."""

import asyncio

import pytest

from course_planner.agent.errors import ModelOutputError, ServiceInputError
from course_planner.agent.models import ReviewedMappings, Skill, SkillMap
from course_planner.agent.skills import (
    SkillMapper,
    check_goal_text,
    compare_sets,
    level_range,
)
from tests.support.fixture_catalog import standard_catalog
from tests.unit.agent.fakes import (
    SIX_SKILLS,
    FakeSearch,
    ScriptedChatModel,
    json_reply,
    make_gateway,
    reviewed,
    skills,
)

LEVELS = (1000, 4999)
NO_ONE = frozenset[str]()
AI_SIX = ("alpha one", "beta two", "gamma three", "delta four", "epsilon five", "zeta six")


def mapper(
    model: ScriptedChatModel | None = None, mappings: ReviewedMappings | None = None
) -> SkillMapper:
    model = model or ScriptedChatModel()
    return SkillMapper(
        make_gateway(model),
        mappings or reviewed("Data Analyst"),
        FakeSearch(standard_catalog()),
    )


def test_skills_reviewed_match_ignores_case_and_punctuation_and_skips_llm() -> None:
    model = ScriptedChatModel()
    result = asyncio.run(mapper(model).map_skills("  data-ANALYST!! ", NO_ONE, LEVELS))
    assert result.source == "reviewed" and result.career == "Data Analyst"
    assert model.calls == []


def test_skills_assess_goal_reviewed_match_is_specific_without_llm() -> None:
    model = ScriptedChatModel()
    assessment = asyncio.run(mapper(model).assess_goal("data analyst"))
    assert (assessment.status, assessment.career) == ("specific", "Data Analyst")
    assert model.calls == []


def test_skills_pending_review_entry_is_ignored() -> None:
    m = mapper(mappings=reviewed("Data Analyst", reviewed_by="PENDING REVIEW"))
    assert m.match_reviewed("data analyst") is None
    assert m.reviewed_careers() == []


def test_skills_ai_generated_map_merges_duplicates_keeping_first_reason() -> None:
    items = [*skills(*AI_SIX), {"name": " ALPHA one ", "reason": "later"}]
    model = ScriptedChatModel(replies=[json_reply({"skills": items})])
    result = asyncio.run(mapper(model).map_skills("underwater basket weaving", NO_ONE, LEVELS))
    assert result.source == "ai_generated" and not result.broad_goal
    assert result.names() == list(AI_SIX)
    assert result.skills[0].reason == "needed for alpha one"


def test_skills_llm_output_with_fewer_than_six_distinct_skills_is_output_error() -> None:
    items = [*skills(*AI_SIX[:5]), {"name": "ALPHA ONE", "reason": "dup"}]
    model = ScriptedChatModel(replies=[json_reply({"skills": items})] * 3)
    with pytest.raises(ModelOutputError):
        asyncio.run(mapper(model).map_skills("x career", NO_ONE, LEVELS))


def test_skills_covered_marking_uses_taken_courses_in_top_hits() -> None:
    result = asyncio.run(mapper().map_skills("data analyst", frozenset({"CS 1110"}), LEVELS))
    covered = {s.name: s.covered for s in result.skills}
    assert covered["python programming"] is True
    assert covered["linear algebra"] is False


def test_skills_covered_marking_makes_no_llm_call() -> None:
    model = ScriptedChatModel()
    marked = mapper(model).mark_covered(
        [Skill(name="python programming")], frozenset({"CS 1110"}), LEVELS
    )
    assert marked[0].covered and model.calls == []


def test_skills_compare_two_careers_splits_shared_and_only_in() -> None:
    mappings = ReviewedMappings(
        careers=(
            reviewed("Data Analyst", *SIX_SKILLS).careers[0],
            reviewed(
                "ML Engineer", "Python Programming", "statistics", "a1", "a2", "a3", "a4"
            ).careers[0],
        )
    )
    result = asyncio.run(
        mapper(mappings=mappings).compare(["data analyst", "ml engineer"], NO_ONE, LEVELS)
    )
    assert result.shared == ("python programming", "statistics")
    assert "machine learning" in result.only_in["Data Analyst"]
    assert result.only_in["ML Engineer"] == ("a1", "a2", "a3", "a4")


@pytest.mark.parametrize(
    "careers",
    [["data analyst"], ["a1 x", "b2 x", "c3 x", "d4 x"], ["data analyst", "Data-Analyst"]],
)
def test_skills_compare_rejects_wrong_count_and_duplicates(careers: list[str]) -> None:
    model = ScriptedChatModel()
    with pytest.raises(ServiceInputError):
        asyncio.run(mapper(model).compare(careers, NO_ONE, LEVELS))
    assert model.calls == []


def test_skills_compare_vague_career_gets_broad_ai_map() -> None:
    vague = {
        "status": "vague",
        "questions": ["Which area?", "Which industry?"],
        "suggested_careers": ["a", "b", "c"],
    }
    model = ScriptedChatModel(replies=[json_reply(vague), json_reply({"skills": skills(*AI_SIX)})])
    result = asyncio.run(mapper(model).compare(["data analyst", "something vague"], NO_ONE, LEVELS))
    assert [m.broad_goal for m in result.maps] == [False, True]
    assert result.maps[1].source == "ai_generated"


@pytest.mark.parametrize("text", ["ab", "   a  ", "", "x" * 201])
def test_skills_check_goal_text_rejects_out_of_range(text: str) -> None:
    with pytest.raises(ServiceInputError):
        check_goal_text(text)


def test_skills_check_goal_text_trims_and_collapses_whitespace() -> None:
    assert check_goal_text("  data   analyst ") == "data analyst"
    assert check_goal_text("abc") == "abc"
    assert len(check_goal_text("x" * 200)) == 200


def test_skills_level_range_by_student_type() -> None:
    assert level_range("undergraduate") == (1000, 4999)
    assert level_range("masters") == (5000, 9999)


def test_skills_compare_sets_counts_normalized_names_once_per_map() -> None:
    maps = [
        SkillMap(career="A", skills=(Skill(name="SQL"), Skill(name="sql!")), source="reviewed"),
        SkillMap(career="B", skills=(Skill(name="Sql"),), source="reviewed"),
    ]
    shared, only_in = compare_sets(maps)
    assert shared == ("sql",) and only_in == {"A": (), "B": ()}
