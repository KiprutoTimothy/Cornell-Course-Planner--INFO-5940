import asyncio
import json
from pathlib import Path

import httpx

from course_planner.catalog.roster import RosterClient
from course_planner.catalog.snapshot import RawRosterResponse, SnapshotStore


def test_roster_lists_terms_and_fetches_subject() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/config/terms.json"):
            return httpx.Response(200, json={"data": ["FA26", "SP26"]})
        return httpx.Response(
            200,
            json={"data": [{"code": "CS 1110", "title": "Python"}]},
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            roster = RosterClient("https://example.test/api/2.0", client)
            assert await roster.list_terms() == ["FA26", "SP26"]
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
