"""Live evaluation metrics: NFR-2.4 counts recommendations; added bundle members are separate."""

from course_planner.evaluation.live import LiveResult, ProfileResult


def test_live_coverage_counts_recommendations_and_reports_added_courses_separately() -> None:
    result = LiveResult(
        [
            ProfileResult("P1", "plan", courses=10, covered=10, added=2, added_explained=2),
            ProfileResult("P2", "plan", courses=10, covered=9, added=0, added_explained=0),
            ProfileResult("P3", "conflict", courses=5, covered=0, added=3, added_explained=0),
        ],
        fabrications_dropped=0,
    )
    assert result.coverage_percent() == 95.0  # conflicts are not plans
    assert result.added_percent() == 100.0
    report = result.markdown()
    assert "| P1 | plan | - | - | 10/10 | 2/2 | 0 |" in report
    assert "not recommendations, so not in NFR-2.4 coverage" in report


def test_live_added_percent_is_none_without_added_courses() -> None:
    result = LiveResult([ProfileResult("P1", "plan", courses=3, covered=3)], 0)
    assert result.added_percent() is None
    assert "explanation: n/a" in result.markdown()
