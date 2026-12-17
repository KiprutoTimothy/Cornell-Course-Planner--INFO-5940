import asyncio
import json
from pathlib import Path

import httpx

from course_planner.catalog.roster import RosterClient
from course_planner.catalog.snapshot import RawRosterResponse, SnapshotStore


def test_roster_lists_terms_and_fetches_subject() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/config/rosters.json"):  # real API shape
            slugs = ["SP26", "SU26", "FA26", "WI27"]
            return httpx.Response(200, json={"data": {"rosters": [{"slug": t} for t in slugs]}})
        return httpx.Response(
            200,
            json={"data": {"classes": [{"code": "CS 1110", "title": "Python"}]}},
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            roster = RosterClient("https://example.test/api/2.0", client)
            assert await roster.list_terms() == ["FA26", "SP26"]  # SU and WI dropped
            raw = await roster.fetch_subject("FA26", "CS")
            assert raw.classes[0]["code"] == "CS 1110"

    asyncio.run(run())


def test_snapshot_save_resume_load_rules_and_round_trip(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path)
    raw = RawRosterResponse(
        term="FA26",
        subject="CS",
        classes=[{"code": "CS 1110", "title": "Python", "credits": 4}],
    )
    store.save_roster("FA26", "CS", raw)
    assert store.has_roster("FA26", "CS")
    courses = list(store.iter_courses())
    assert len(courses) == 1
    assert courses[0].code == "CS 1110"
    assert store.load_rules() == []
    store.save_rules([])
    assert json.loads(store.rules_path.read_text(encoding="utf-8")) == []


REAL_CLASS = {
    "subject": "CS",
    "catalogNbr": "3110",
    "titleShort": "Functional Progr",
    "titleLong": "Functional Programming and Data Structures",
    "description": "Advanced programming.",
    "catalogPrereq": "CS 2110 or equivalent.",
    "catalogCoreq": None,
    "catalogForbiddenOverlaps": "CS 3111, ENGRD 3110",
    "catalogOutcomes": ["Design functional programs."],
    "lastTermsOffered": "2026FA, 2026SP, 2025SU",
    "crseAttrs": [{"descrformal": "AS-Symbolic and Mathematical Reasoning"}],
    "enrollGroups": [{"unitsMinimum": 4.0, "unitsMaximum": 4.0}],
}


def test_real_roster_class_maps_to_course_record_and_merges_terms(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path)
    store.save_roster(
        "FA26", "CS", RawRosterResponse(term="FA26", subject="CS", classes=[REAL_CLASS])
    )
    newer = dict(REAL_CLASS, lastTermsOffered="2026FA", description="Newest text.")
    store.save_roster("SP27", "CS", RawRosterResponse(term="SP27", subject="CS", classes=[newer]))

    courses = list(store.iter_courses())

    assert len(courses) == 1  # one record per code across terms
    course = courses[0]
    assert course.code == "CS 3110"
    assert course.title == "Functional Programming and Data Structures"
    assert course.description == "Newest text."  # newest term wins
    assert course.credits_min == course.credits_max == 4
    assert course.prerequisite_text == "CS 2110 or equivalent."
    assert course.forbidden_overlaps == ("CS 3111", "ENGRD 3110")
    assert set(course.terms_offered) == {"SP26", "FA26", "SP27"}  # summer terms dropped
    assert course.roster_url == "https://classes.cornell.edu/browse/roster/SP27/class/CS/3110"
