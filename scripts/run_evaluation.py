"""FR-10.3: run the evaluation and write a dated report to evaluation/reports/.

    uv run python scripts/run_evaluation.py          # prerequisite agreement only
    uv run python scripts/run_evaluation.py --live   # plus the live metrics (index and model)

Outside Docker, point the app at the local model: `LLM_BASE_URL=http://localhost:11434/v1`.
"""

import argparse
import asyncio
from pathlib import Path

from course_planner.config import get_settings
from course_planner.evaluation.cases import load_profiles
from course_planner.evaluation.live import LiveResult, run_live
from course_planner.evaluation.runner import run_evaluation

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "evaluation" / "profiles.json"
CASE_PATH = ROOT / "evaluation" / "prerequisite-cases.json"
REPORT_DIR = ROOT / "evaluation" / "reports"


def live_run() -> LiveResult:
    from course_planner.web.composition import build_core

    core = build_core(get_settings())
    return asyncio.run(run_live(core, load_profiles(PROFILE_PATH)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the FR-10.3 evaluation.")
    parser.add_argument("--live", action="store_true", help="run the profiles on the model")
    live = live_run() if parser.parse_args().live else None
    report = run_evaluation(PROFILE_PATH, CASE_PATH, live)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    suffix = "-live" if live else ""
    path = REPORT_DIR / f"evaluation-{report.evaluated_at[:10]}{suffix}.md"
    path.write_text(report.markdown(), encoding="utf-8")
    print(report.markdown())
    print(f"Report written to {path}")


if __name__ == "__main__":
    main()
