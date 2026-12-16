"""C23 Skill Mapper: career goal to skills (FR-2, BR-GOL, BR-SKL, BR-CMP).

Reviewed mappings come from the committed JSON. An entry whose `reviewed_by` is still
`PENDING_REVIEW` is a draft and is not used as reviewed (BR-SKL-9).
"""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Literal

from course_planner.agent.errors import ServiceInputError
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import (
    GOAL_MAX,
    GOAL_MIN,
    MAX_FOLLOW_UP_ROUNDS,
    CareerComparison,
    GoalAssessment,
    ReviewedMapping,
    ReviewedMappings,
    Skill,
    SkillMap,
    SkillMapDraft,
    merge_skills,
    normalize_name,
)
from course_planner.agent.ports import SearchPort
from course_planner.agent.prompt_library import load_prompt

PENDING_REVIEW = "PENDING REVIEW"
COVERED_TOP_K = 5  # BR-SKL-7

LevelRange = tuple[int, int]


def level_range(student_type: Literal["undergraduate", "masters"]) -> LevelRange:
    """FR-3.7: undergraduates see 1000 to 4000 level, master's students 5000 and above."""
    return (1000, 4999) if student_type == "undergraduate" else (5000, 9999)


def check_goal_text(text: str, field: str = "Career goal") -> str:
    """BR-GOL-1: 3 to 200 characters after trimming; checked before any LLM use."""
    clean = " ".join(text.split())
    if not GOAL_MIN <= len(clean) <= GOAL_MAX:
        raise ServiceInputError(f"{field} must be {GOAL_MIN} to {GOAL_MAX} characters.")
    return clean


def load_reviewed(path: Path) -> ReviewedMappings:
    """Read the committed reviewed-mappings JSON; a missing file means no reviewed careers."""
    if not path.exists():
        return ReviewedMappings(careers=())
    return ReviewedMappings.model_validate_json(path.read_text(encoding="utf-8"))


def compare_sets(maps: Sequence[SkillMap]) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    """BR-CMP-3: shared = normalized names in 2 or more maps; the rest are only in their map."""
    per_map = [{normalize_name(s.name) for s in m.skills} for m in maps]
    counts: dict[str, int] = {}
    for names in per_map:
        for name in names:
            counts[name] = counts.get(name, 0) + 1
    shared = tuple(sorted(n for n, c in counts.items() if c >= 2))
    only_in = {
        m.career: tuple(sorted(n for n in names if counts[n] == 1))
        for m, names in zip(maps, per_map, strict=True)
    }
    return shared, only_in


class SkillMapper:
    def __init__(self, gateway: LLMGateway, reviewed: ReviewedMappings, search: SearchPort) -> None:
        self._gateway = gateway
        self._search = search
        self._reviewed = {
            normalize_name(name): entry
            for entry in reviewed.careers
            if entry.reviewed_by != PENDING_REVIEW
            for name in (entry.career, *entry.aliases)
        }

    def reviewed_careers(self) -> list[str]:
        return sorted({entry.career for entry in self._reviewed.values()})

    def match_reviewed(self, goal: str) -> ReviewedMapping | None:
        """BR-GOL-2: normalized exact match on a reviewed career name or alias."""
        return self._reviewed.get(normalize_name(goal))

    async def assess_goal(self, goal: str, answers: Sequence[str] = ()) -> GoalAssessment:
        """BR-GOL-2 and BR-GOL-3: reviewed match, else one structured call."""
        match = self.match_reviewed(goal)
        if match is not None:
            return GoalAssessment(status="specific", career=match.career)
        return await self._gateway.structured(
            load_prompt("assess_goal"),
            {"goal": goal, "answers": "\n".join(answers) or "(none)"},
            GoalAssessment,
        )

    def mark_covered(
        self, skills: Iterable[Skill], taken: frozenset[str], levels: LevelRange
    ) -> tuple[Skill, ...]:
        """BR-SKL-7: covered if a taken course is in the skill's top 5 search hits. No LLM."""
        out = []
        for skill in skills:
            hits = self._search.query(skill.name, COVERED_TOP_K, levels[0], levels[1])
            covered = any(hit.code in taken for hit in hits)
            out.append(skill.model_copy(update={"covered": covered}))
        return tuple(out)

    async def map_skills(
        self, career: str, taken: frozenset[str], levels: LevelRange, broad_goal: bool = False
    ) -> SkillMap:
        """Reviewed mapping if one exists (BR-SKL-2), else one structured call (BR-SKL-3)."""
        match = self.match_reviewed(career)
        if match is not None:
            skills, source, name = match.skills, "reviewed", match.career
        else:
            draft = await self._gateway.structured(
                load_prompt("map_skills"), {"career": career}, SkillMapDraft
            )
            skills, source, name = merge_skills(draft.skills), "ai_generated", career
        return SkillMap(
            career=name,
            skills=self.mark_covered(skills, taken, levels),
            source="reviewed" if source == "reviewed" else "ai_generated",
            broad_goal=broad_goal,
        )

    async def compare(
        self, careers: Sequence[str], taken: frozenset[str], levels: LevelRange
    ) -> CareerComparison:
        """BR-CMP: 2 to 3 distinct careers, mapped one after another; no plan is built."""
        clean = [check_goal_text(c, "Career") for c in careers]
        if not 2 <= len({normalize_name(c) for c in clean}) == len(clean) <= 3:
            raise ServiceInputError("Compare 2 to 3 different careers.")
        maps = []
        for career in clean:
            assessment = await self.assess_goal(career)
            name = assessment.career if assessment.status == "specific" else career
            maps.append(
                await self.map_skills(
                    name or career, taken, levels, broad_goal=assessment.status == "vague"
                )
            )
        shared, only_in = compare_sets(maps)
        return CareerComparison(maps=tuple(maps), shared=shared, only_in=only_in)

    async def draft_reviewed_mapping(self, career: str) -> ReviewedMapping:
        """Draft for the team to review (BR-SKL-9); it stays a draft until a person signs it."""
        draft = await self._gateway.structured(
            load_prompt("map_skills"), {"career": check_goal_text(career, "Career")}, SkillMapDraft
        )
        return ReviewedMapping(
            career=career, skills=merge_skills(draft.skills), reviewed_by=PENDING_REVIEW
        )


def follow_up_exhausted(rounds: int) -> bool:
    """F1:A: after 3 vague rounds the goal is mapped as a broad AI-generated career."""
    return rounds >= MAX_FOLLOW_UP_ROUNDS
