"""Timing limits for the deterministic code (NFR-S-PERF-2, NFR-S-PERF-3; TSD-2)."""

import time
from dataclasses import dataclass

import pytest

from course_planner.planner import fix_plan, rank_candidates, validate_plan
from course_planner.prereq import CourseReq
from tests.support.fixture_catalog import FixtureCatalog, reference_chain
from tests.support.strategies import ALL_CODES, CATALOG, make_plan, make_profile


@dataclass(frozen=True)
class Hit:
    code: str


@pytest.mark.parametrize(("low", "high"), [(1, 20), (12, 16)])  # (12, 16) runs the fill loop
def test_validate_plus_fix_under_one_second(low: int, high: int) -> None:  # NFR-S-PERF-2
    codes = [c for c in ALL_CODES if c not in ("CS 1112", "CS 2112")]  # avoid overlaps
    layout = {"SP27": codes[:10], "FA27": codes[10:], "SP28": [], "FA28": []}
    plan = make_plan(layout)
    profile = make_profile(credit_min=low, credit_max=high)
    start = time.perf_counter()
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    elapsed = time.perf_counter() - start
    assert result.plan is not None or result.conflict is not None
    assert elapsed < 1.0, f"validate plus fix took {elapsed:.3f} s"


def test_ranking_200_candidates_under_two_seconds() -> None:  # NFR-S-PERF-3
    cat = FixtureCatalog()
    for i in range(200):
        prereq = CourseReq(code=f"SYN {1000 + i - 1}") if i % 3 else None
        cat.add(
            f"SYN {1000 + i}",
            f"Synthetic course {i}",
            prereq=prereq,
            description=f"topic{i % 7} synthetic",
        )
    hits = {f"skill{s}": [Hit(f"SYN {1000 + i}") for i in range(s, 200, 5)] for s in range(5)}
    profile = make_profile(avoid_topics="topic3; topic5", completed=["SYN 1000"])
    start = time.perf_counter()
    result = rank_candidates(hits, profile, cat, reference_chain(cat))
    elapsed = time.perf_counter() - start
    assert len(result.recommendations) == 199
    assert elapsed < 2.0, f"ranking took {elapsed:.3f} s"
