"""CareerService (C27): goal, follow-ups, skill edits, comparison (BR-GOL, BR-SKL, BR-CMP)."""

from collections.abc import Sequence

from course_planner.agent.errors import ServiceInputError
from course_planner.agent.models import (
    EDIT_SKILLS_MAX,
    EDIT_SKILLS_MIN,
    MAX_FOLLOW_UP_ROUNDS,
    GoalState,
    Skill,
    SkillMap,
    merge_skills,
)
from course_planner.agent.services.models import (
    ComparisonView,
    GoalView,
    SessionState,
    SkillEditForm,
    SkillsView,
)
from course_planner.agent.services.profile import require_profile
from course_planner.agent.skills import (
    SkillMapper,
    check_goal_text,
    follow_up_exhausted,
    level_range,
)


def with_skills(s: SessionState, skill_map: SkillMap) -> SessionState:
    """Store the skill map and mirror its names into the profile (U3 D5, BR-SKL-8)."""
    profile = require_profile(s).model_copy(update={"skills": skill_map.names()})
    return s.model_copy(update={"skill_map": skill_map, "profile": profile})


class CareerService:
    def __init__(self, mapper: SkillMapper) -> None:
        self._mapper = mapper

    def reviewed_careers(self) -> list[str]:
        return self._mapper.reviewed_careers()

    async def submit_goal(
        self, s: SessionState, goal: str, answers: Sequence[str] = ()
    ) -> tuple[SessionState, GoalView]:
        """Map a goal, or ask follow-up questions while it is vague (refinement R7)."""
        profile = require_profile(s)
        clean = check_goal_text(goal)
        if len(answers) > MAX_FOLLOW_UP_ROUNDS:
            raise ServiceInputError(f"At most {MAX_FOLLOW_UP_ROUNDS} follow-up answers.")
        given = tuple(check_goal_text(a, "Answer") for a in answers)
        levels = level_range(profile.student_type)
        taken = profile.taken()

        assessment = await self._mapper.assess_goal(clean, given)
        if assessment.status == "specific" and assessment.career:
            skill_map = await self._mapper.map_skills(assessment.career, taken, levels)
        elif follow_up_exhausted(len(given)):
            skill_map = await self._mapper.map_skills(clean, taken, levels, broad_goal=True)
        else:
            state = GoalState(goal=clean, rounds=len(given), answers=given, last=assessment)
            view = GoalView(
                status="follow_up",
                questions=assessment.questions,
                suggested_careers=assessment.suggested_careers,
                round=len(given) + 1,
            )
            return s.model_copy(update={"goal": state}), view

        state = GoalState(goal=clean, rounds=len(given), answers=given, last=assessment)
        new = with_skills(s.model_copy(update={"goal": state}), skill_map)
        return new, GoalView(status="mapped", skill_map=skill_map, round=len(given))

    def edit_skills(self, s: SessionState, form: SkillEditForm) -> tuple[SessionState, SkillsView]:
        """BR-SKL-6: 1 to 15 skills after merging; new covered marks (BR-SKL-7)."""
        profile = require_profile(s)
        if s.skill_map is None:
            raise ServiceInputError("Map a career goal before editing skills.")
        skills = merge_skills([Skill(name=e.name, reason=e.reason) for e in form.skills if e.name])
        if not EDIT_SKILLS_MIN <= len(skills) <= EDIT_SKILLS_MAX:
            raise ServiceInputError(f"Keep {EDIT_SKILLS_MIN} to {EDIT_SKILLS_MAX} skills.")
        marked = self._mapper.mark_covered(
            skills, profile.taken(), level_range(profile.student_type)
        )
        skill_map = s.skill_map.model_copy(update={"skills": marked})
        return with_skills(s, skill_map), SkillsView(skills=marked)

    async def compare(self, s: SessionState, careers: list[str]) -> ComparisonView:
        """BR-CMP: read-only; the session does not change."""
        profile = require_profile(s)
        comparison = await self._mapper.compare(
            careers, profile.taken(), level_range(profile.student_type)
        )
        return ComparisonView(comparison=comparison)
