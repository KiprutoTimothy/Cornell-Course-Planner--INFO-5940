from pathlib import Path

from course_planner.evaluation.runner import run_evaluation

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "evaluation" / "profiles.json"
CASE_PATH = ROOT / "evaluation" / "prerequisite-cases.json"
REPORT_DIR = ROOT / "evaluation" / "reports"


def main() -> None:
    report = run_evaluation(PROFILE_PATH, CASE_PATH)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    date = report.evaluated_at[:10]
    path = REPORT_DIR / f"evaluation-{date}.md"
    path.write_text(report.markdown(), encoding="utf-8")
    print(report.markdown())
    print(f"Report written to {path}")


if __name__ == "__main__":
    main()
