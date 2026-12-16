"""C15 Planning Models: validated data shapes for profile, plan, and planner results.

Design: aidlc-docs/construction/u3-planner/functional-design/domain-entities.md
"""

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from course_planner.planner import errors
from course_planner.prereq import Verdict

COURSE_CODE_PATTERN = r"^[A-Z]{2,5} \d{4}$"
TERM_PATTERN = r"^(SP|FA)\d{2}$"
MAX_CODES = 80
MAX_TEXT = 500
MAX_SHORT_TEXT = 100

CourseCode = Annotated[str, StringConstraints(pattern=COURSE_CODE_PATTERN)]
TermCode = Annotated[str, StringConstraints(pattern=TERM_PATTERN)]
TermType = Literal["fall", "spring"]

HORIZON: tuple[str, ...] = ("SP27", "FA27", "SP28", "FA28")
"""Every term a plan may use, in time order (FR-6.1)."""


def term_key(term: str) -> tuple[int, int]:
    """Sort key for fall and spring term codes: spring before fall in the same year."""
    return (int(term[2:]), 0 if term.startswith("SP") else 1)


def term_type(term: str) -> TermType:
    return "fall" if term.startswith("FA") else "spring"


def plan_terms(graduation_term: str) -> list[str]:
    """Horizon terms from SP27 to the earlier of the graduation term and FA28 (BR-HOR-1)."""
    end = term_key(graduation_term)
    return [term for term in HORIZON if term_key(term) <= end]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------------------------
# Profile
# --------------------------------------------------------------------------------------------


class ConfirmedPrerequisites(_Model):
    """CR-1 checklist state (FR-1.9)."""

    clauses: dict[CourseCode, frozenset[str]] = Field(default_factory=dict)
    codes_from_checklist: frozenset[CourseCode] = frozenset()

    def clauses_for(self, code: str) -> frozenset[str]:
        """Clause IDs confirmed for this course only (FR-1.9.4)."""
        return self.clauses.get(code, frozenset())


class StudentProfile(_Model):
    """The student's session profile (FR-1). In memory only (FR-1.7)."""

    student_type: Literal["undergraduate", "masters"]
    program: Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT)]
    college: Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT)]
    year: Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT)]
    graduation_term: TermCode
    credit_min: int
    credit_max: int
    completed: list[CourseCode] = Field(default_factory=list)
    in_progress: list[CourseCode] = Field(default_factory=list)
    unknown_codes: list[Annotated[str, StringConstraints(max_length=20)]] = Field(
        default_factory=list, max_length=MAX_CODES
    )
    fixed: dict[CourseCode, TermCode] = Field(default_factory=dict)
    unavailable_terms: frozenset[TermCode] = frozenset()
    interests: Annotated[str, StringConstraints(max_length=MAX_TEXT)] = ""
    avoid_topics: Annotated[str, StringConstraints(max_length=MAX_TEXT)] = ""
    skills: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        default_factory=list, max_length=50
    )
    confirmed: ConfirmedPrerequisites = Field(default_factory=ConfirmedPrerequisites)

    @model_validator(mode="after")
    def _check(self) -> "StudentProfile":
        if not (1 <= self.credit_min <= self.credit_max <= 30):  # BR-CRD-1
            raise errors.credit_range_invalid(self.credit_min, self.credit_max)
        if len(self.completed) + len(self.in_progress) > MAX_CODES or len(self.fixed) > MAX_CODES:
            raise errors.too_many_codes(MAX_CODES)
        if term_key(self.graduation_term) < term_key(HORIZON[0]):  # BR-HOR-4
            raise errors.graduation_too_early(self.graduation_term)
        allowed = plan_terms(self.graduation_term)
        for term in self.fixed.values():  # BR-PIN-1
            if term not in allowed:
                raise errors.term_outside_horizon(term, allowed)
        return self

    def taken(self) -> frozenset[str]:
        """Completed, in-progress (FR-1.3), and checklist-confirmed codes (FR-1.9.3)."""
        return (
            frozenset(self.completed)
            | frozenset(self.in_progress)
            | self.confirmed.codes_from_checklist
        )


# --------------------------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------------------------


class OfferingStatus(_Model):
    """C16 offering-term status of a course in a term (BR-OFF-3)."""

    status: Literal["ok", "wrong_term", "uncertain"]
    reason: Literal["none", "not_recent", "no_history"] = "none"
    term_types_seen: frozenset[TermType] = frozenset()
    last_offered: str | None = None


class PlannedCourse(_Model):
    """One course in one term. `verdict` and `offering` are filled by the validator for display."""

    code: CourseCode
    credits: int = Field(ge=0, le=30)
    credits_min: int = Field(ge=0, le=30)
    credits_max: int = Field(ge=0, le=30)
    skills: list[str] = Field(default_factory=list)
    explanation: str = ""
    verdict: Verdict | None = None
    offering: OfferingStatus | None = None
    fixed: bool = False

    @property
    def variable_credits(self) -> bool:
        return self.credits_min < self.credits_max


class Plan(_Model):
    """A multi-term plan. Term keys in time order; blocked terms stay, empty (BR-HOR-2)."""

    terms: dict[TermCode, list[PlannedCourse]] = Field(default_factory=dict)

    def ordered_terms(self) -> list[str]:
        return sorted(self.terms, key=term_key)

    def codes(self) -> list[str]:
        return [c.code for term in self.ordered_terms() for c in self.terms[term]]

    def locate(self, code: str) -> tuple[str, PlannedCourse] | None:
        """The first term holding `code`, in time order, and its entry."""
        for term in self.ordered_terms():
            for course in self.terms[term]:
                if course.code == code:
                    return term, course
        return None


class ViolationKind(StrEnum):
    """Every rule the validator checks (domain-entities.md 3.4)."""

    UNKNOWN_COURSE = "unknown_course"
    DUPLICATE_COURSE = "duplicate_course"
    ALREADY_TAKEN = "already_taken"
    OUTSIDE_HORIZON = "outside_horizon"
    UNAVAILABLE_TERM = "unavailable_term"
    FIXED_MISPLACED = "fixed_misplaced"
    PREREQ_ORDER = "prereq_order"
    COREQ_ORDER = "coreq_order"
    WRONG_OFFERING_TERM = "wrong_offering_term"
    OVERLAP_TAKEN = "overlap_taken"
    OVERLAP_IN_PLAN = "overlap_in_plan"
    CREDITS_OUT_OF_RANGE = "credits_out_of_range"
    CREDITS_OVER = "credits_over"
    CREDITS_UNDER = "credits_under"


class Violation(_Model):
    kind: ViolationKind
    course: str | None = None
    term: str | None = None
    detail: str


class PlanChangeNote(_Model):
    """One change the Fixer made (BR-FIX-2, BR-FIX-5)."""

    code: str
    action: Literal[
        "moved",
        "placed_fixed",
        "credits_adjusted",
        "removed_duplicate",
        "removed_taken",
        "removed_unknown",
    ]
    from_term: str | None = None
    to_term: str | None = None
    reason: str


class RelaxOption(_Model):
    """A constraint the student may relax in a conflict (FR-6.6, domain-entities.md 3.7)."""

    kind: Literal["credit_range", "number_of_courses", "add_semester", "move_fixed_course"]
    courses: tuple[str, ...] = ()
    term: str | None = None
    credit_min: int | None = None
    credit_max: int | None = None


class PlanConflict(_Model):
    violations: tuple[Violation, ...] = ()
    courses: tuple[str, ...] = ()
    unplaced: tuple[str, ...] = ()
    summary: str
    options: tuple[RelaxOption, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _has_cause(self) -> "PlanConflict":
        if not self.violations and not self.unplaced:
            raise ValueError("a conflict needs at least one violation or unplaced course")
        return self


class FixResult(_Model):
    """Either a valid plan or a conflict, never both (BR-FIX-4)."""

    plan: Plan | None
    changes: tuple[PlanChangeNote, ...] = ()
    conflict: PlanConflict | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "FixResult":
        if (self.plan is None) == (self.conflict is None):
            raise ValueError("a fix result holds exactly one of plan or conflict")
        return self


# --------------------------------------------------------------------------------------------
# Edits
# --------------------------------------------------------------------------------------------

PlanAction = Literal["swap", "move", "add", "remove", "set_credits", "block_term"]


class PlanChange(_Model):
    """A structured plan edit proposed by the agent (FR-7.1). Fields used depend on `action`."""

    action: PlanAction
    code: CourseCode | None = None
    old_code: CourseCode | None = None
    new_code: CourseCode | None = None
    term: TermCode | None = None
    credits: int | None = Field(default=None, ge=0, le=30)

    @model_validator(mode="after")
    def _required(self) -> "PlanChange":
        need: dict[str, tuple[str, ...]] = {
            "swap": ("old_code", "new_code"),
            "move": ("code", "term"),
            "add": ("code", "term"),
            "remove": ("code",),
            "set_credits": ("code", "credits"),
            "block_term": ("term",),
        }
        if any(getattr(self, name) is None for name in need[self.action]):
            raise errors.change_incomplete(self.action)
        return self


ProfileField = Literal[
    "student_type",
    "program",
    "college",
    "year",
    "graduation_term",
    "credit_min",
    "credit_max",
    "completed",
    "in_progress",
    "fixed",
    "unavailable_terms",
    "interests",
    "avoid_topics",
    "skills",
    "confirm_items",
    "unconfirm_items",
]


class ProfileChange(_Model):
    """A profile edit (FR-7.3) or a CR-1 checklist confirmation (FR-1.9).

    For `confirm_items` and `unconfirm_items`, `course` is the course whose checklist was used
    and `items` are item IDs: a course code is a course item, anything else a clause ID.
    """

    field: ProfileField
    value: Any = None
    course: CourseCode | None = None
    items: tuple[Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT)], ...] = ()


class EditResult(_Model):
    """An edited copy of the plan and profile, not yet validated (C20)."""

    plan: Plan
    profile: StudentProfile
    changed: tuple[str, ...] = ()
    protected: frozenset[str] = frozenset()


# --------------------------------------------------------------------------------------------
# Recommendations
# --------------------------------------------------------------------------------------------


class Recommendation(_Model):
    code: str
    title: str
    credits_min: int
    credits_max: int
    roster_url: str
    skills_covered: tuple[str, ...] = Field(min_length=1)
    new_skills: tuple[str, ...] = ()
    missing_prereqs: int = Field(ge=0)
    verdict: Verdict
    avoided_topic: str | None = None
    placeable: bool = True
    overlaps_with: str | None = None
    rank: int = Field(ge=1)


class RankResult(_Model):
    recommendations: tuple[Recommendation, ...] = ()
    avoid_applied: bool = True
