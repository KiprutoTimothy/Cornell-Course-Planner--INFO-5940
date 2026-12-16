from pathlib import Path

from course_planner.evaluation.cases import (
    load_prerequisite_cases,
    load_profiles,
)

ROOT = Path(__file__).resolve().parents[3]


def test_evaluation_fixture_counts() -> None:
    profiles = load_profiles(ROOT / "evaluation" / "profiles.json")
    cases = load_prerequisite_cases(ROOT / "evaluation" / "prerequisite-cases.json")

    assert len(profiles) == 10
    assert len(cases) == 40
    assert all(case.reviewer == "Erick" for case in cases)
