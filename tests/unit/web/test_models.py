import pytest
from pydantic import ValidationError

from course_planner.web.models import PlanCourse, ProfileForm


def test_profile_form_accepts_valid_input() -> None:
    form = ProfileForm(
        student_type="undergraduate",
        program="Information Science",
        college="Cornell",
        year="Junior",
        graduation_term="SP27",
        credit_min=12,
        credit_max=18,
    )
    assert form.credit_min == 12


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("graduation_term", "2027"),
        ("credit_min", 31),
        ("student_type", "unknown"),
    ],
)
def test_profile_form_rejects_invalid_input(field: str, value: object) -> None:
    values = {
        "student_type": "undergraduate",
        "program": "Information Science",
        "college": "Cornell",
        "year": "Junior",
        "graduation_term": "SP27",
        "credit_min": 12,
        "credit_max": 18,
    }
    values[field] = value
    with pytest.raises(ValidationError):
        ProfileForm.model_validate(values)


@pytest.mark.parametrize(
    "url",
    [
        "http://classes.cornell.edu/browse/roster",
        "https://example.com/course",
        "https://classes.cornell.edu.example.com/course",
    ],
)
def test_plan_course_rejects_non_official_roster_links(url: str) -> None:
    with pytest.raises(ValidationError):
        PlanCourse(
            code="CS 1110",
            title="Introductory Computing",
            credits=4,
            roster_url=url,
        )
