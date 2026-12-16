from typing import Annotated, Literal

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


class _View(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileForm(_View):
    student_type: Literal["undergraduate", "masters"]
    program: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    college: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    year: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    graduation_term: Annotated[str, StringConstraints(pattern=r"^(SP|FA)\d{2}$")]
    credit_min: int = Field(ge=1, le=30)
    credit_max: int = Field(ge=1, le=30)

    @field_validator("program", "college", "year")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field is required")
        return value

    @model_validator(mode="after")
    def validate_credit_range(self) -> "ProfileForm":
        if self.credit_min > self.credit_max:
            raise ValueError("Minimum credits cannot exceed maximum credits")
        return self


class ProfileView(_View):
    profile: dict[str, object]
    csrf_token: str


class ConstraintsView(_View):
    fixed_courses: list[str] = Field(default_factory=list, max_length=50)
    unavailable_terms: list[str] = Field(default_factory=list, max_length=50)
    interests: list[str] = Field(default_factory=list, max_length=50)
    avoid_topics: list[str] = Field(default_factory=list, max_length=50)


class CoursesView(_View):
    completed: list[str] = Field(max_length=50)
    in_progress: list[str] = Field(max_length=50)
    unknown_codes: list[str] = Field(default_factory=list, max_length=50)


class ChecklistItem(_View):
    item_id: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    kind: Literal["course", "clause"]
    label: Annotated[str, StringConstraints(max_length=300)]
    checked: bool = False
    outside_catalog: bool = False


class ChecklistView(_View):
    code: str
    items: list[ChecklistItem] = Field(max_length=100)
    message: str | None = None


class RecheckView(_View):
    code: str
    added: list[str] = Field(default_factory=list, max_length=100)
    removed: list[str] = Field(default_factory=list, max_length=100)
    changed: list[str] = Field(default_factory=list, max_length=100)


class ConfirmedPrerequisitesView(_View):
    courses: list[str] = Field(default_factory=list, max_length=1000)
    clauses_by_course: dict[str, list[str]] = Field(default_factory=dict, max_length=100)


class PlanCourse(_View):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,5} \d{4}$")]
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    credits: int = Field(ge=0, le=30)
    skills: list[str] = Field(default_factory=list, max_length=30)
    explanation: Annotated[str, StringConstraints(max_length=1000)] = ""
    prerequisite_status: Literal["Met", "Not met", "Needs review"] = "Needs review"
    offering_status: Annotated[str, StringConstraints(max_length=100)] = ""
    roster_url: AnyHttpUrl | None = None

    @field_validator("roster_url")
    @classmethod
    def require_official_roster_host(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and (value.host != "classes.cornell.edu" or value.scheme != "https"):
            raise ValueError("Course links must use the official Cornell Class Roster")
        return value


class PlanView(_View):
    terms: dict[str, list[PlanCourse]] = Field(max_length=8)
    advisory: str
    message: str | None = None


class ConflictOption(_View):
    kind: Literal["edit_skills", "relax_constraint"]
    label: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    choice: Annotated[str, StringConstraints(max_length=100)] = ""

    @model_validator(mode="after")
    def require_choice_for_constraint(self) -> "ConflictOption":
        if self.kind == "relax_constraint" and not self.choice:
            raise ValueError("A constraint choice is required")
        return self


class ConflictView(_View):
    summary: Annotated[str, StringConstraints(max_length=1000)]
    options: list[ConflictOption] = Field(max_length=10)


class RevisionView(_View):
    answer: str
    plan: PlanView | None = None
    changed: list[str] = Field(default_factory=list)


class GoalView(_View):
    skills: list[str] = Field(default_factory=list, max_length=30)
    source: Literal["reviewed", "ai-generated", "fixture", "follow-up"] = "ai-generated"
    question: Annotated[str, StringConstraints(max_length=500)] | None = None
    suggested_careers: list[str] = Field(default_factory=list, max_length=6)
    covered_skills: list[str] = Field(default_factory=list, max_length=30)


class CareerComparison(_View):
    career: Annotated[str, StringConstraints(max_length=100)]
    skills: list[str] = Field(max_length=30)
    source: Literal["reviewed", "ai-generated", "fixture"]

    @field_validator("career")
    @classmethod
    def trim_career(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Career name is required")
        return value


class ComparisonView(_View):
    careers: list[CareerComparison] = Field(min_length=2, max_length=3)
    shared: list[str] = Field(max_length=30)


class HealthView(_View):
    status: str
    detail: dict[str, str] = Field(default_factory=dict)


class CoursesForm(_View):
    completed: Annotated[str, StringConstraints(max_length=1000)] = ""
    in_progress: Annotated[str, StringConstraints(max_length=1000)] = ""
    csrf_token: str

    @field_validator("completed", "in_progress")
    @classmethod
    def limit_course_count(cls, value: str) -> str:
        if sum(bool(item.strip()) for item in value.split(",")) > 50:
            raise ValueError("Enter no more than 50 courses per list")
        return value


class ConstraintsForm(_View):
    fixed_courses: Annotated[str, StringConstraints(max_length=1000)] = ""
    unavailable_terms: Annotated[str, StringConstraints(max_length=200)] = ""
    interests: Annotated[str, StringConstraints(max_length=500)] = ""
    avoid_topics: Annotated[str, StringConstraints(max_length=500)] = ""
    csrf_token: str

    @field_validator("fixed_courses", "unavailable_terms", "interests", "avoid_topics")
    @classmethod
    def limit_constraint_count(cls, value: str) -> str:
        if sum(bool(item.strip()) for item in value.replace("\n", ",").split(",")) > 50:
            raise ValueError("Enter no more than 50 values in each constraint")
        return value


class ChecklistForm(_View):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,5} \d{4}$")]
    checked: list[str] = Field(default_factory=list)
    csrf_token: str

    @field_validator("checked")
    @classmethod
    def limit_item_ids(cls, values: list[str]) -> list[str]:
        if len(values) > 100 or any(len(value) > 120 for value in values):
            raise ValueError("Too many prerequisite checklist items")
        return values


class CareerForm(_View):
    goal: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    csrf_token: str

    @field_validator("goal")
    @classmethod
    def trim_goal(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a career goal")
        return value


class FollowUpForm(_View):
    answer: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    csrf_token: str

    @field_validator("answer")
    @classmethod
    def trim_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter an answer")
        return value


class CareerCompareForm(_View):
    careers: Annotated[str, StringConstraints(max_length=1500)]
    csrf_token: str

    @field_validator("careers")
    @classmethod
    def validate_careers(cls, value: str) -> str:
        careers = [
            career.strip() for career in value.replace("\n", ",").split(",") if career.strip()
        ]
        if not 2 <= len(careers) <= 3:
            raise ValueError("Compare between two and three careers")
        if len({career.casefold() for career in careers}) != len(careers):
            raise ValueError("Choose each career only once")
        if any(len(career) > 100 for career in careers):
            raise ValueError("Career names must be at most 100 characters")
        return ",".join(careers)

    def career_list(self) -> list[str]:
        return self.careers.split(",")


class SkillEditForm(_View):
    skills: Annotated[str, StringConstraints(max_length=1000)]
    csrf_token: str

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, value: str) -> str:
        skills = [skill.strip() for skill in value.splitlines() if skill.strip()]
        if len(skills) > 30 or any(len(skill) > 100 for skill in skills):
            raise ValueError("Enter at most 30 skills, each no longer than 100 characters")
        if len({skill.casefold() for skill in skills}) != len(skills):
            raise ValueError("Each skill may appear only once")
        return "\n".join(skills)


class ConflictChoiceForm(_View):
    choice: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    csrf_token: str


class ChatForm(_View):
    message: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    csrf_token: str

    @field_validator("message")
    @classmethod
    def trim_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a message")
        return value
