"""C27 session state, input forms, and view models (domain-entities.md section 5, Q16:A).

`SessionState` is immutable. Every service method returns `(new_state, view)` and the caller
(U5's Session Store) stores the new state only when the call succeeds, so a failed call leaves
the session unchanged (BR-SVC-1, Q17:A).
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from course_planner.agent.models import (
    CareerComparison,
    GoalState,
    RevisionProposal,
    Skill,
    SkillMap,
)
from course_planner.planner import (
    Plan,
    PlanChangeNote,
    PlanConflict,
    RankResult,
    Recommendation,
    RelaxOption,
    StudentProfile,
    Violation,
)
from course_planner.planner.models import MAX_SHORT_TEXT, MAX_TEXT, TERM_PATTERN
from course_planner.prereq import Verdict


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SessionState(_Model):
    profile: StudentProfile | None = None
    goal: GoalState | None = None
    skill_map: SkillMap | None = None
    ranked: RankResult | None = None
    picked: tuple[str, ...] = ()
    plan: Plan | None = None
    conflict: PlanConflict | None = None
    pending_profile_change: RevisionProposal | None = None


# Forms ------------------------------------------------------------------------------------

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_SHORT_TEXT)]
Term = Annotated[str, StringConstraints(pattern=TERM_PATTERN)]


class ProfileForm(_Model):
    student_type: Literal["undergraduate", "masters"]
    program: Short
    college: Short
    year: Short
    graduation_term: Term
    credit_min: int
    credit_max: int


class ConstraintsForm(_Model):
    fixed: dict[str, Term] = Field(default_factory=dict)
    unavailable_terms: frozenset[Term] = frozenset()
    interests: Annotated[str, StringConstraints(max_length=MAX_TEXT)] = ""
    avoid_topics: Annotated[str, StringConstraints(max_length=MAX_TEXT)] = ""


class SkillEdit(_Model):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class SkillEditForm(_Model):
    skills: tuple[SkillEdit, ...] = Field(max_length=50)


class RelaxChoice(_Model):
    """Index of the chosen option in the open conflict's `options`."""

    option: int = Field(ge=0, le=10)


# Views ------------------------------------------------------------------------------------


class ProfileView(_Model):
    profile: StudentProfile


class CoursesView(_Model):
    completed: tuple[str, ...]
    in_progress: tuple[str, ...]
    unknown_codes: tuple[str, ...]


class ConstraintsView(_Model):
    profile: StudentProfile


class ChecklistItemView(_Model):
    item_id: str
    kind: Literal["course", "clause"]
    label: str
    satisfied: bool
    outside_catalog: bool


class ChecklistView(_Model):
    course: str
    items: tuple[ChecklistItemView, ...]


class RecheckView(_Model):
    verdicts: dict[str, Verdict]
    plan: Plan | None = None
    notes: tuple[str, ...] = ()


class ConfirmedView(_Model):
    codes: tuple[str, ...]
    clauses: dict[str, tuple[str, ...]]


class GoalView(_Model):
    status: Literal["mapped", "follow_up"]
    skill_map: SkillMap | None = None
    questions: tuple[str, ...] = ()
    suggested_careers: tuple[str, ...] = ()
    round: int = 0


class SkillsView(_Model):
    skills: tuple[Skill, ...]


class ComparisonView(_Model):
    comparison: CareerComparison


class PlanView(_Model):
    plan: Plan
    recommendations: tuple[Recommendation, ...] = ()
    changes: tuple[PlanChangeNote, ...] = ()
    avoid_applied: bool = True
    advisory_notice: bool = True  # US-9.1: always shown with a plan


class ConflictView(_Model):
    summary: str
    options: tuple[RelaxOption, ...]
    violations: tuple[Violation, ...] = ()
    unplaced: tuple[str, ...] = ()


class ChainView(_Model):
    course: str
    missing: tuple[str, ...]


class RevisionView(_Model):
    answer: str
    plan: Plan | None = None
    changed: bool = False
    notes: tuple[str, ...] = ()
    needs_confirmation: bool = False
    conflict: ConflictView | None = None


class DeepHealth(_Model):
    model: Literal["ok", "unreachable", "warming_up", "circuit_open"]
    checks: dict[str, bool] = Field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.model == "ok" and all(self.checks.values())
