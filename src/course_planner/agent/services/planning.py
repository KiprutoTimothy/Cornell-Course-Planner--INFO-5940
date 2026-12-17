"""PlanningService (C27): first plan, conflict relax, chains, verdicts (Flow 1, BR-PLN, BR-CON).

Grounding and validation run inside the graph, so no caller can skip them (BR-SVC-3).
"""

from typing import Any

from langgraph.errors import GraphRecursionError

from course_planner.agent.errors import ModelOutputError, ServiceInputError, StateError
from course_planner.agent.graph import RECURSION_LIMIT, GraphDeps, build_planning_graph
from course_planner.agent.services.models import (
    ChainView,
    ConflictView,
    PlanView,
    RelaxChoice,
    SessionState,
)
from course_planner.agent.services.profile import require_profile
from course_planner.agent.skills import level_range
from course_planner.agent.tools import normalize_code
from course_planner.planner import PlanConflict, RelaxOption, StudentProfile, extension_term
from course_planner.planner.validator import prereq_verdict
from course_planner.prereq import Verdict


def conflict_view(conflict: PlanConflict) -> ConflictView:
    return ConflictView(
        summary=conflict.summary,
        options=conflict.options,
        violations=conflict.violations,
        unplaced=conflict.unplaced,
    )


def relax(
    option: RelaxOption, profile: StudentProfile, picked: tuple[str, ...]
) -> tuple[StudentProfile, tuple[str, ...]]:
    """BR-CON-3: apply the chosen option to copies of the profile and the picked list."""
    data: dict[str, Any] = profile.model_dump()
    if option.kind == "credit_range":
        data["credit_min"] = option.credit_min or profile.credit_min
        data["credit_max"] = option.credit_max or profile.credit_max
    elif option.kind == "number_of_courses":
        picked = tuple(c for c in picked if c not in option.courses)
    elif option.kind == "add_semester":
        term = option.term or extension_term(profile)
        if term is None:
            raise ServiceInputError("No semester can be added within the 4-semester limit.")
        data["graduation_term"] = term
    else:  # move_fixed_course
        data["fixed"] = {c: t for c, t in profile.fixed.items() if c not in option.courses}
    return StudentProfile.model_validate(data), picked


class PlanningService:
    def __init__(self, deps: GraphDeps) -> None:
        self._deps = deps
        self._full = build_planning_graph(deps)
        self._from_assign = build_planning_graph(deps, entry="assign")

    async def _run(self, graph: Any, state: dict[str, Any]) -> dict[str, Any]:
        try:
            result: dict[str, Any] = await graph.ainvoke(
                state, config={"recursion_limit": RECURSION_LIMIT}
            )
        except GraphRecursionError as exc:
            raise ModelOutputError() from exc
        return result

    async def create_plan(self, s: SessionState) -> tuple[SessionState, PlanView | ConflictView]:
        profile = require_profile(s)
        if s.skill_map is None or not profile.skills:
            raise StateError()
        result = await self._run(
            self._full,
            {
                "profile": profile,
                "career": s.skill_map.career,
                "levels": level_range(profile.student_type),
            },
        )
        return self._finish(s, profile, result)

    async def resolve_conflict(
        self, s: SessionState, choice: RelaxChoice
    ) -> tuple[SessionState, PlanView | ConflictView]:
        """BR-CON: relax one stored option, re-enter at term assignment with the same picks."""
        profile = require_profile(s)
        if s.conflict is None or s.ranked is None or s.skill_map is None:
            raise StateError()
        if choice.option >= len(s.conflict.options):
            raise ServiceInputError("Choose one of the listed options.")
        relaxed, picked = relax(s.conflict.options[choice.option], profile, s.picked)
        result = await self._run(
            self._from_assign,
            {
                "profile": relaxed,
                "career": s.skill_map.career,
                "levels": level_range(relaxed.student_type),
                "ranked": s.ranked,
                "picked": list(picked),
                "attempts": 0,
            },
        )
        if result.get("conflict") is not None:
            # BR-CON-5: the relaxed profile is not kept when it still does not fit.
            new = s.model_copy(update={"conflict": result["conflict"]})
            return new, conflict_view(result["conflict"])
        return self._finish(s, relaxed, result)

    def _finish(
        self, s: SessionState, profile: StudentProfile, result: dict[str, Any]
    ) -> tuple[SessionState, PlanView | ConflictView]:
        ranked = result["ranked"]
        common = {"profile": profile, "ranked": ranked, "picked": tuple(result["picked"])}
        if result.get("conflict") is not None:
            new = s.model_copy(update=common | {"conflict": result["conflict"], "plan": s.plan})
            return new, conflict_view(result["conflict"])
        plan = result["plan"]
        new = s.model_copy(update=common | {"plan": plan, "conflict": None})
        view = PlanView(
            plan=plan,
            recommendations=ranked.recommendations,
            changes=tuple(result.get("fixer_changes", ())),
            avoid_applied=ranked.avoid_applied,
        )
        return new, view

    def prerequisite_chain(self, s: SessionState, code: str) -> ChainView:
        profile = require_profile(s)
        clean = normalize_code(code)
        if clean is None or not self._deps.catalog.has_course(clean):
            raise ServiceInputError("That course is not in the loaded catalog.")
        missing = self._deps.chain_builder(clean, profile.taken())
        return ChainView(course=clean, missing=tuple(sorted(missing)))

    def verdicts_for(self, s: SessionState, codes: list[str]) -> dict[str, Verdict]:
        profile = require_profile(s)
        out: dict[str, Verdict] = {}
        for code in codes[:80]:
            clean = normalize_code(code)
            if clean and self._deps.catalog.has_course(clean):
                out[clean] = prereq_verdict(clean, profile.taken(), profile, self._deps.catalog)
        return out
