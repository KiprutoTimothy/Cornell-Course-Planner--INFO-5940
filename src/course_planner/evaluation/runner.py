import re
from pathlib import Path

from course_planner.config import get_settings
from course_planner.evaluation.cases import (
    load_prerequisite_cases,
    load_profiles,
)
from course_planner.evaluation.report import EvaluationReport, utc_evaluation_time

CORE_SUBJECTS = frozenset({"CS", "INFO", "ORIE", "STSCI", "MATH", "ECE", "BTRY", "ECON"})


def run_evaluation(
    profile_path: Path,
    prerequisite_case_path: Path,
) -> EvaluationReport:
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

    settings = get_settings()
    return EvaluationReport(
        evaluated_at=utc_evaluation_time(),
        model=settings.active_model,
        profile_count=len(profiles),
        prerequisite_case_count=len(cases),
        reviewed_case_count=reviewed_case_count,
        fabricated_course_count=None,
        prerequisite_agreement_percent=None,
        plan_validity_percent=None,
        explanation_coverage_percent=None,
        recommendation_relevance_percent=None,
        median_first_plan_seconds=None,
        unreviewed_case_count=unreviewed,
        blocked_reason=(
            "Awaiting real U4 service integration; no outcome metrics run."
            if unreviewed == 0
            else "Awaiting reviewed cases and real U4 service integration; no outcome metrics run."
        ),
    )


def _is_core_course(code: str) -> bool:
    match = re.fullmatch(r"([A-Z]{2,5}) \d{4}", code)
    return match is not None and match.group(1) in CORE_SUBJECTS
