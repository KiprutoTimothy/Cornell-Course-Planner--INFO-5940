"""FR-10.3 metrics on the real services (Build and Test).

Prerequisite agreement is deterministic (U2 parser and evaluator on the 40 reviewed cases).
The live metrics run each evaluation profile through U1 to U4 with the configured model:
fabricated courses (NFR-2.1), plan validity (NFR-2.3), explanation coverage (NFR-2.4) and
time to first plan (NFR-1.1). Recommendation relevance (NFR-2.5) needs two human reviewers;
the report lists each profile's top-5 recommendations for them.
"""

import statistics
import time
from dataclasses import dataclass, field

from course_planner.agent import AgentError
from course_planner.agent import services as u4
from course_planner.agent.models import MAX_FOLLOW_UP_ROUNDS
from course_planner.evaluation.cases import EvaluationProfile, PrerequisiteCase
from course_planner.planner import PlannerInputError, validate_plan
from course_planner.prereq import evaluate, pattern_stored_rule
from course_planner.prereq.rules import evaluate_stored
from course_planner.web.composition import Core

GRADUATION_TERM = "FA28"  # the full 4-term horizon (FR-6.1)


@dataclass
class ProfileResult:
    profile_id: str
    outcome: str  # "plan", "conflict" or "error: ..."
    seconds: float | None = None
    valid: bool | None = None
    shown_codes: list[str] = field(default_factory=list)
    unknown_shown: list[str] = field(default_factory=list)
    courses: int = 0  # recommended courses in the plan (NFR-2.4 counts recommendations)
    covered: int = 0
    added: int = 0  # prerequisite or corequisite courses added to a bundle (no mapped skill)
    added_explained: int = 0  # of those, with a verdict and an explanation
    top5: list[str] = field(default_factory=list)


@dataclass
class LiveResult:
    profiles: list[ProfileResult]
    fabrications_dropped: int

    @property
    def plans(self) -> list[ProfileResult]:
        return [p for p in self.profiles if p.outcome == "plan"]

    def fabricated(self) -> int:
        """Courses shown to the student that are not in the catalog (NFR-2.1)."""
        return sum(len(p.unknown_shown) for p in self.profiles)

    def validity_percent(self) -> float | None:
        plans = self.plans
        return 100.0 * sum(bool(p.valid) for p in plans) / len(plans) if plans else None

    def coverage_percent(self) -> float | None:
        """NFR-2.4: recommended courses in the plan that name a mapped skill and show status."""
        total = sum(p.courses for p in self.plans)
        return 100.0 * sum(p.covered for p in self.plans) / total if total else None

    def added_percent(self) -> float | None:
        """Bundle members (not recommendations) with a prerequisite status and an explanation."""
        total = sum(p.added for p in self.plans)
        return 100.0 * sum(p.added_explained for p in self.plans) / total if total else None

    def median_seconds(self) -> float | None:
        times = [p.seconds for p in self.plans if p.seconds is not None]
        return statistics.median(times) if times else None

    def markdown(self) -> str:
        lines = [
            "\n## Live run per profile\n",
            "| Profile | Outcome | First plan (s) | Valid | Recommendations explained "
            "| Added prerequisites explained | Shown codes not in catalog |",
            "|---|---|---|---|---|---|---|",
        ]
        for p in self.profiles:
            seconds = f"{p.seconds:.1f}" if p.seconds is not None else "-"
            valid = "-" if p.valid is None else ("yes" if p.valid else "no")
            unknown = ", ".join(p.unknown_shown) or "0"
            lines.append(
                f"| {p.profile_id} | {p.outcome} | {seconds} | {valid} | "
                f"{p.covered}/{p.courses} | {p.added_explained}/{p.added} | {unknown} |"
            )
        added = self.added_percent()
        lines.append(
            "\nAdded prerequisites and corequisites with a status and an explanation: "
            f"{'n/a' if added is None else f'{added:.1f}%'} (not recommendations, so not in "
            "NFR-2.4 coverage)\n"
        )
        lines.append(
            f"\nFabricated codes caught and removed by grounding: {self.fabrications_dropped}\n"
        )
        lines.append("\n## Top-5 recommendations for relevance review (NFR-2.5)\n")
        lines.append("Two reviewers mark each course relevant or not for the profile's goal.\n")
        for p in self.profiles:
            lines.append(f"- **{p.profile_id}**: {', '.join(p.top5) or '(none)'}")
        return "\n".join(lines) + "\n"


def prerequisite_agreement(cases: list[PrerequisiteCase]) -> tuple[float, list[str]]:
    """Percent of cases whose verdict matches the reviewed label, and the IDs that differ."""
    wrong: list[str] = []
    for case in cases:
        taken = frozenset(case.taken)
        stored = pattern_stored_rule(case.course, "prerequisite", case.original_text)
        if stored is not None:
            status = evaluate_stored(stored, taken).status.value
        else:  # not pattern-parseable: stored unverified in the snapshot (BR-ING-3)
            status = evaluate(None, taken, case.original_text, verified=False).status.value
        if status != case.expected_status:
            wrong.append(case.case_id)
    return 100.0 * (len(cases) - len(wrong)) / len(cases), wrong


async def run_profile(core: Core, p: EvaluationProfile) -> ProfileResult:
    s = u4.SessionState()
    try:
        s, _ = core.profile.update_profile(
            s,
            u4.ProfileForm(
                student_type=p.student_type,
                program="Evaluation profile",
                college="Evaluation",
                year="Evaluation",
                graduation_term=GRADUATION_TERM,
                credit_min=p.credit_min,
                credit_max=p.credit_max,
            ),
        )
        s, _ = core.profile.set_courses(s, ", ".join(p.completed), ", ".join(p.in_progress))
        start = time.perf_counter()
        s, goal = await core.career.submit_goal(s, p.career_goal)
        if goal.status == "follow_up":  # answer every round: a broad mapping (BR-GOL-4)
            answers = (p.career_goal,) * MAX_FOLLOW_UP_ROUNDS
            s, goal = await core.career.submit_goal(s, p.career_goal, answers)
        s, view = await core.planning.create_plan(s)
        seconds = time.perf_counter() - start
    except (AgentError, PlannerInputError) as exc:
        return ProfileResult(p.profile_id, f"error: {type(exc).__name__}")

    if isinstance(view, u4.ConflictView):
        return ProfileResult(p.profile_id, "conflict", seconds=seconds)
    assert s.profile is not None
    plan = view.plan
    planned = [c for t in plan.ordered_terms() for c in plan.terms[t] if not c.fixed]
    recommended = [c for c in planned if c.skills]  # skills come from the ranked list only
    added = [c for c in planned if not c.skills]
    shown = plan.codes() + [r.code for r in view.recommendations]
    return ProfileResult(
        p.profile_id,
        "plan",
        seconds=seconds,
        valid=validate_plan(plan, s.profile, core.catalog) == [],
        shown_codes=shown,
        unknown_shown=sorted({c for c in shown if not core.catalog.has_course(c)}),
        courses=len(recommended),
        covered=sum(
            c.verdict is not None
            and any(skill.lower() in c.explanation.lower() for skill in c.skills)
            for c in recommended
        ),
        added=len(added),
        added_explained=sum(c.verdict is not None and bool(c.explanation) for c in added),
        top5=[r.code for r in view.recommendations[:5]],
    )


async def run_live(core: Core, profiles: list[EvaluationProfile]) -> LiveResult:
    results = []
    for profile in profiles:
        result = await run_profile(core, profile)
        print(f"  {result.profile_id}: {result.outcome}", flush=True)
        results.append(result)
    return LiveResult(results, len(core.grounding.dropped))
