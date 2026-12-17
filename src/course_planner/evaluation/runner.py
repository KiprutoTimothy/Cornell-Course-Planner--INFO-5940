import re
from pathlib import Path

from course_planner.config import get_settings
from course_planner.evaluation.cases import (
    load_prerequisite_cases,
    load_profiles,
)
from course_planner.evaluation.live import LiveResult, prerequisite_agreement
from course_planner.evaluation.report import EvaluationReport, utc_evaluation_time

CORE_SUBJECTS = frozenset({"CS", "INFO", "ORIE", "STSCI", "MATH", "ECE", "BTRY", "ECON"})


def run_evaluation(
    profile_path: Path,
    prerequisite_case_path: Path,
    live: LiveResult | None = None,
) -> EvaluationReport:
    """Validate the cases, measure prerequisite agreement, and add live metrics if given."""
    profiles = load_profiles(profile_path)
    cases = load_prerequisite_cases(prerequisite_case_path)

    for profile in profiles:
        codes = (*profile.completed, *profile.in_progress)
        if any(not _is_core_course(code) for code in codes):
            raise ValueError(f"{profile.profile_id} contains a course outside the core subjects")
    if any(not _is_core_course(case.course) for case in cases):
        raise ValueError("A prerequisite case course is outside the core subjects")
    if any(not _is_core_course(code) for case in cases for code in case.taken):
        raise ValueError("A prerequisite case history contains a course outside the core subjects")

    reviewed_case_count = sum(case.reviewer is not None for case in cases)
    unreviewed = len(cases) - reviewed_case_count

    agreement, wrong = prerequisite_agreement(cases)
    details = f"\nPrerequisite cases that disagree: {', '.join(wrong) or 'none'}\n"
    if live is None:
        status = "Prerequisite agreement measured; live metrics not run (use --live)."
    else:
        status = f"Live run: {len(live.plans)} of {len(profiles)} profiles produced a plan."
        details += live.markdown()
    if unreviewed:
        status += f" {unreviewed} prerequisite cases are not reviewed."

    settings = get_settings()
    return EvaluationReport(
        evaluated_at=utc_evaluation_time(),
        model=settings.active_model,
        profile_count=len(profiles),
        prerequisite_case_count=len(cases),
        reviewed_case_count=reviewed_case_count,
        fabricated_course_count=live.fabricated() if live else None,
        prerequisite_agreement_percent=agreement,
        plan_validity_percent=live.validity_percent() if live else None,
        explanation_coverage_percent=live.coverage_percent() if live else None,
        recommendation_relevance_percent=None,  # NFR-2.5: two human reviewers
        median_first_plan_seconds=live.median_seconds() if live else None,
        unreviewed_case_count=unreviewed,
        blocked_reason=status,
        details=details,
    )


def _is_core_course(code: str) -> bool:
    match = re.fullmatch(r"([A-Z]{2,5}) \d{4}", code)
    return match is not None and match.group(1) in CORE_SUBJECTS
