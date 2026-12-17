from pathlib import Path

from course_planner.evaluation.runner import run_evaluation

ROOT = Path(__file__).resolve().parents[2]


def test_evaluation_runner_writes_report_shape() -> None:
    report = run_evaluation(
        ROOT / "evaluation" / "profiles.json",
        ROOT / "evaluation" / "prerequisite-cases.json",
    )

    assert report.profile_count == 10
    assert report.prerequisite_case_count == 40
    assert report.fabricated_course_count is None
    assert report.prerequisite_agreement_percent is not None  # deterministic, always measured
    assert report.reviewed_case_count == 40
    assert report.unreviewed_case_count == 0
    assert "Not measured" in report.markdown()
    assert "# Evaluation Report" in report.markdown()
