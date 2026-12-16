import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class EvaluationProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    student_type: str
    career_goal: str
    completed: tuple[str, ...] = ()
    in_progress: tuple[str, ...] = ()
    credit_min: int = Field(ge=1, le=30)
    credit_max: int = Field(ge=1, le=30)


class PrerequisiteCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    course: str
    original_text: str
    taken: tuple[str, ...] = ()
    expected_status: str
    reviewer: str | None = None


def load_profiles(path: Path) -> list[EvaluationProfile]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [EvaluationProfile.model_validate(item) for item in data]


def load_prerequisite_cases(path: Path) -> list[PrerequisiteCase]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [PrerequisiteCase.model_validate(item) for item in data]
