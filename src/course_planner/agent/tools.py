"""C25 Agent Tools for the revision agent (business-logic-model.md section 7).

Follows technical-environment.md Example 4: tools are read-only, inputs are clamped, results
come only from the snapshot, and session limits are bound in the factory. Proposal tools return
a `RevisionProposal` as the tool artifact and change nothing (SEC-P-3, LLM06).
"""

import re
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError

from course_planner.agent.models import RevisionProposal
from course_planner.agent.ports import CatalogReader, SearchPort
from course_planner.planner import (
    ChainBuilder,
    Plan,
    PlanChange,
    ProfileChange,
    StudentProfile,
    validate_plan,
)
from course_planner.planner.models import COURSE_CODE_PATTERN
from course_planner.planner.validator import prereq_verdict

PROPOSAL_TOOLS = frozenset({"propose_plan_change", "propose_profile_change", "request_replan"})
_CODE = re.compile(COURSE_CODE_PATTERN)
DESCRIPTION_EXCERPT = 400


@dataclass(frozen=True)
class ToolContext:
    """Read-only session data bound into the tools; the model never passes these."""

    catalog: CatalogReader
    search: SearchPort
    chain_builder: ChainBuilder
    profile: StudentProfile
    plan: Plan | None
    min_level: int
    max_level: int


def normalize_code(code: str) -> str | None:
    """Uppercase and single-space a code; None if it is not a course code."""
    clean = " ".join(code.upper().split())[:20]
    return clean if _CODE.match(clean) else None


def make_tools(ctx: ToolContext) -> list[BaseTool]:
    """Build the 9 tools bound to this session (C25)."""

    def known(code: str) -> str | None:
        clean = normalize_code(code)
        return clean if clean and ctx.catalog.has_course(clean) else None

    @tool
    def search_courses(skill: str, limit: int = 8) -> list[dict[str, str | int]]:
        """Search the loaded Cornell catalog for courses that teach a skill.

        Returns only courses that exist in the local snapshot.
        """
        hits = ctx.search.query(skill[:200], max(1, min(limit, 15)), ctx.min_level, ctx.max_level)
        return [
            {"code": h.code, "title": h.title, "credits": h.credits_max, "url": h.roster_url}
            for h in hits
        ]

    @tool
    def get_course(code: str) -> dict[str, Any]:
        """Look up one course in the catalog: title, credits, offered terms, link."""
        clean = known(code)
        course = ctx.catalog.get_course(clean) if clean else None
        if clean is None or course is None:
            return {"error": "not in catalog"}
        return {
            "code": clean,
            "title": course.title,
            "credits": f"{course.credits_min}-{course.credits_max}",
            "offered": ctx.catalog.offering_terms(clean),
            "url": course.roster_url,
        }

    @tool
    def check_prerequisites(code: str) -> dict[str, Any]:
        """Check whether the student meets a course's prerequisites now."""
        clean = known(code)
        if clean is None:
            return {"error": "not in catalog"}
        verdict = prereq_verdict(clean, ctx.profile.taken(), ctx.profile, ctx.catalog)
        return {
            "code": clean,
            "status": verdict.status.value,
            "missing": sorted(verdict.missing),
            "catalog_text": verdict.original_text[:DESCRIPTION_EXCERPT],
        }

    @tool
    def get_prerequisite_chain(code: str) -> dict[str, Any]:
        """List the courses the student still needs before a course, in any order."""
        clean = known(code)
        if clean is None:
            return {"error": "not in catalog"}
        return {"code": clean, "missing": sorted(ctx.chain_builder(clean, ctx.profile.taken()))}

    @tool
    def validate_current_plan() -> list[dict[str, str | None]]:
        """List the rule problems in the student's current plan (empty if valid)."""
        if ctx.plan is None:
            return []
        return [
            {"kind": v.kind.value, "course": v.course, "term": v.term, "detail": v.detail}
            for v in validate_plan(ctx.plan, ctx.profile, ctx.catalog)
        ]

    @tool
    def explain_course(code: str) -> dict[str, Any]:
        """Why a planned course is in the plan: its term, skills, and stored explanation."""
        clean = normalize_code(code)
        found = ctx.plan.locate(clean) if ctx.plan and clean else None
        if found is None:
            return {"error": "not in the plan"}
        term, course = found
        return {
            "code": course.code,
            "term": term,
            "skills": course.skills,
            "explanation": course.explanation,
        }

    @tool(response_format="content_and_artifact")
    def propose_plan_change(
        action: str,
        code: str | None = None,
        old_code: str | None = None,
        new_code: str | None = None,
        term: str | None = None,
        credits: int | None = None,
    ) -> tuple[str, RevisionProposal | None]:
        """Propose one plan change: swap, move, add, remove, set_credits, or block_term.

        The change is checked and applied by the app, not by you.
        """
        try:
            change = PlanChange.model_validate(
                {
                    "action": action,
                    "code": normalize_code(code) if code else None,
                    "old_code": normalize_code(old_code) if old_code else None,
                    "new_code": normalize_code(new_code) if new_code else None,
                    "term": term.upper() if term else None,
                    "credits": credits,
                }
            )
        except ValidationError:
            return "invalid change: check the action and its fields", None
        return "proposal recorded", RevisionProposal(kind="plan", plan_change=change)

    @tool(response_format="content_and_artifact")
    def propose_profile_change(
        field: str,
        quote: str,
        value: str | int | list[str] | None = None,
        course: str | None = None,
        items: list[str] | None = None,
    ) -> tuple[str, RevisionProposal | None]:
        """Propose one profile or skill change the student stated.

        `quote` must be the student's exact words that state the change.
        """
        try:
            change = ProfileChange.model_validate(
                {
                    "field": field,
                    "value": value,
                    "course": normalize_code(course) if course else None,
                    "items": tuple(items or ()),
                }
            )
            proposal = RevisionProposal(kind="profile", profile_change=change, quote=quote[:300])
        except ValidationError:
            return "invalid change: check the field and value", None
        return "proposal recorded", proposal

    @tool(response_format="content_and_artifact")
    def request_replan() -> tuple[str, RevisionProposal]:
        """Rebuild the whole plan from scratch. Only when the student explicitly asks."""
        return "replan requested", RevisionProposal(kind="replan")

    return [
        search_courses,
        get_course,
        check_prerequisites,
        get_prerequisite_chain,
        validate_current_plan,
        explain_course,
        propose_plan_change,
        propose_profile_change,
        request_replan,
    ]
