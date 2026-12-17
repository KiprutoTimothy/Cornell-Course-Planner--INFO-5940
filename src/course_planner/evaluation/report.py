from datetime import UTC, datetime

from pydantic import BaseModel


class EvaluationReport(BaseModel):
    evaluated_at: str
    model: str | None
    profile_count: int
    prerequisite_case_count: int
    reviewed_case_count: int
    fabricated_course_count: int | None
    prerequisite_agreement_percent: float | None
    plan_validity_percent: float | None
    explanation_coverage_percent: float | None
    recommendation_relevance_percent: float | None
    median_first_plan_seconds: float | None
    unreviewed_case_count: int
    blocked_reason: str
    details: str = ""

    @staticmethod
    def _metric(value: float | int | None, suffix: str = "%") -> str:
        return "Not measured" if value is None else f"{value:.1f}{suffix}"

    def markdown(self) -> str:
        median_time = (
            "Not measured"
            if self.median_first_plan_seconds is None
            else f"{self.median_first_plan_seconds:.3f} seconds"
        )
        return (
            f"# Evaluation Report\n\n"
            f"- Date: {self.evaluated_at}\n"
            f"- Configured model: {self.model or 'Not configured'}\n"
            f"- Fabricated courses: {self._metric(self.fabricated_course_count, '')}\n"
            f"- Prerequisite verdict agreement: "
            f"{self._metric(self.prerequisite_agreement_percent)}\n"
            f"- Plan validity: {self._metric(self.plan_validity_percent)}\n"
            f"- Explanation coverage: {self._metric(self.explanation_coverage_percent)}\n"
            f"- Recommendation relevance: "
            f"{self._metric(self.recommendation_relevance_percent)}\n"
            f"- Median first-plan time: {median_time}\n"
            f"- Reviewed prerequisite cases: {self.reviewed_case_count}\n"
            f"- Unreviewed prerequisite cases: {self.unreviewed_case_count}\n"
            f"- Evaluation status: {self.blocked_reason}\n"
            f"{self.details}"
        )


def utc_evaluation_time() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
