"""U4 entities and LLM output models (domain-entities.md sections 2 to 4).

LLM output models are validated with Pydantic; invalid output is a failed attempt (BR-GW-1).
"""

import re
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from course_planner.planner import PlanChange, ProfileChange
from course_planner.planner.models import COURSE_CODE_PATTERN, TERM_PATTERN
from course_planner.prereq import Rule

SKILL_NAME_MAX = 60
SKILL_REASON_MAX = 200
LLM_SKILLS_MIN, LLM_SKILLS_MAX = 6, 12  # FR-2.3
EDIT_SKILLS_MIN, EDIT_SKILLS_MAX = 1, 15  # Q6:A
GOAL_MIN, GOAL_MAX = 3, 200
MAX_FOLLOW_UP_ROUNDS = 3  # F1:A
EXPLANATION_MAX = 400

SkillName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
SkillReason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Code = Annotated[str, StringConstraints(pattern=COURSE_CODE_PATTERN)]


def normalize_name(text: str) -> str:
    """Lowercase, drop punctuation, collapse spaces: used for career and skill matching."""
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Skill(_Model):
    name: SkillName
    reason: SkillReason = ""
    covered: bool = False


def merge_skills(skills: list[Skill] | tuple[Skill, ...]) -> tuple[Skill, ...]:
    """Merge skills with the same normalized name, keeping the first one (BR-SKL-5)."""
    seen: set[str] = set()
    out: list[Skill] = []
    for skill in skills:
        key = normalize_name(skill.name)
        if key and key not in seen:
            seen.add(key)
            out.append(skill)
    return tuple(out)


class SkillMap(_Model):
    career: Annotated[str, StringConstraints(max_length=GOAL_MAX)]
    skills: tuple[Skill, ...] = Field(min_length=EDIT_SKILLS_MIN, max_length=EDIT_SKILLS_MAX)
    source: Literal["reviewed", "ai_generated"]
    broad_goal: bool = False

    def names(self) -> list[str]:
        return [s.name for s in self.skills]


class ReviewedMapping(_Model):
    career: str
    aliases: tuple[str, ...] = ()
    skills: tuple[Skill, ...] = Field(min_length=LLM_SKILLS_MIN, max_length=LLM_SKILLS_MAX)
    reviewed_by: str
    reviewed_on: date | None = None


class ReviewedMappings(_Model):
    careers: tuple[ReviewedMapping, ...]


class GoalAssessment(_Model):
    """LLM output of `assess_goal` (Q2:A, refinement R6)."""

    status: Literal["specific", "vague"]
    career: Annotated[str, StringConstraints(max_length=GOAL_MAX)] | None = None
    questions: tuple[Annotated[str, StringConstraints(max_length=300)], ...] = ()
    suggested_careers: tuple[Annotated[str, StringConstraints(max_length=GOAL_MAX)], ...] = ()

    @model_validator(mode="after")
    def _shape(self) -> "GoalAssessment":
        if self.status == "specific" and not self.career:
            raise ValueError("a specific goal needs a career")
        if self.status == "vague" and not (
            2 <= len(self.questions) <= 3 and len(self.suggested_careers) == 3
        ):
            raise ValueError("a vague goal needs 2 to 3 questions and 3 suggested careers")
        return self


class GoalState(_Model):
    goal: Annotated[str, StringConstraints(max_length=GOAL_MAX)]
    rounds: int = Field(default=0, ge=0, le=MAX_FOLLOW_UP_ROUNDS)
    answers: tuple[Annotated[str, StringConstraints(max_length=GOAL_MAX)], ...] = Field(
        default=(), max_length=MAX_FOLLOW_UP_ROUNDS
    )
    last: GoalAssessment | None = None


class CareerComparison(_Model):
    maps: tuple[SkillMap, ...] = Field(min_length=2, max_length=3)
    shared: tuple[str, ...] = ()
    only_in: dict[str, tuple[str, ...]] = Field(default_factory=dict)


# LLM output models ----------------------------------------------------------------------------


class SkillMapDraft(_Model):
    skills: list[Skill] = Field(min_length=LLM_SKILLS_MIN, max_length=LLM_SKILLS_MAX)

    @model_validator(mode="after")
    def _enough_after_merge(self) -> "SkillMapDraft":
        if len(merge_skills(self.skills)) < LLM_SKILLS_MIN:  # BR-SKL-5
            raise ValueError("fewer than 6 distinct skills")
        return self


class Assignment(_Model):
    code: Annotated[str, StringConstraints(max_length=20)]
    term: Annotated[str, StringConstraints(pattern=TERM_PATTERN)]


class TermAssignment(_Model):
    assignments: list[Assignment] = Field(max_length=40)


class Explanation(_Model):
    code: Annotated[str, StringConstraints(max_length=20)]
    text: Annotated[str, StringConstraints(max_length=EXPLANATION_MAX)]


class ExplanationBatch(_Model):
    items: list[Explanation] = Field(max_length=40)


def _tag_rule(node: Any) -> Any:
    """Add the `kind` tag a model often leaves out of leaves: `code` is a course, `reason` a
    review clause, a one-item group is "all". A group of several items without a tag is
    ambiguous and is left for validation to reject (the rule is then stored unverified)."""
    if isinstance(node, dict):
        node = dict(node)
        if "kind" not in node:
            if "code" in node:
                node["kind"] = "course"
            elif "reason" in node:
                node["kind"] = "review"
            elif isinstance(node.get("items"), list) and len(node["items"]) == 1:
                node["kind"] = "all"  # one item: "all" and "any" mean the same
        if isinstance(node.get("items"), list):
            node["items"] = [_tag_rule(item) for item in node["items"]]
    return node


class RuleDraft(BaseModel):
    rule: Rule

    @field_validator("rule", mode="before")
    @classmethod
    def _tag_leaves(cls, value: Any) -> Any:
        return _tag_rule(value)


# Agent ----------------------------------------------------------------------------------------


class RevisionProposal(_Model):
    """A proposal returned by a proposal tool; never applied by the tool (SEC-P-3)."""

    kind: Literal["plan", "profile", "replan"]
    plan_change: PlanChange | None = None
    profile_change: ProfileChange | None = None
    quote: Annotated[str, StringConstraints(max_length=300)] = ""
