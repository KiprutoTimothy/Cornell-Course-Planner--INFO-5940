"""U3 Planner: the deterministic planning core (C15 to C20). Owner: Timothy.

Public API per unit-of-work.md (U3 "Provides"). No model or LLM library is imported here.
"""

from course_planner.planner.editor import apply_plan_change, apply_profile_change
from course_planner.planner.errors import PlannerInputError
from course_planner.planner.fixer import fix_plan
from course_planner.planner.models import (
    HORIZON,
    ConfirmedPrerequisites,
    EditResult,
    FixResult,
    OfferingStatus,
    Plan,
    PlanChange,
    PlanChangeNote,
    PlanConflict,
    PlannedCourse,
    ProfileChange,
    RankResult,
    Recommendation,
    RelaxOption,
    StudentProfile,
    Violation,
    ViolationKind,
)
from course_planner.planner.ports import CatalogReader, ChainBuilder, CourseInfo, SearchHit
from course_planner.planner.ranker import avoid_topics, rank_candidates
from course_planner.planner.terms import (
    extension_term,
    offering_status,
    overlaps,
    placeable_terms,
    plan_terms,
    term_credits,
)
from course_planner.planner.validator import annotate_plan, validate_plan

__all__ = [
    "HORIZON",
    "CatalogReader",
    "ChainBuilder",
    "ConfirmedPrerequisites",
    "CourseInfo",
    "EditResult",
    "FixResult",
    "OfferingStatus",
    "Plan",
    "PlanChange",
    "PlanChangeNote",
    "PlanConflict",
    "PlannedCourse",
    "PlannerInputError",
    "ProfileChange",
    "RankResult",
    "Recommendation",
    "RelaxOption",
    "SearchHit",
    "StudentProfile",
    "Violation",
    "ViolationKind",
    "annotate_plan",
    "apply_plan_change",
    "apply_profile_change",
    "avoid_topics",
    "extension_term",
    "fix_plan",
    "offering_status",
    "overlaps",
    "placeable_terms",
    "plan_terms",
    "rank_candidates",
    "term_credits",
    "validate_plan",
]
