import asyncio
from pathlib import Path

import httpx

from course_planner.catalog.roster import RosterClient
from course_planner.catalog.snapshot import RawRosterResponse, SnapshotStore
from course_planner.config import get_settings


async def run() -> None:
    settings = get_settings()
    snapshot = SnapshotStore(Path("data/snapshot"))
    async with httpx.AsyncClient() as client:
        roster = RosterClient(
            "https://classes.cornell.edu/api/2.0",
            client,
            min_interval_s=1.0,
        )
        terms = await roster.list_terms()
        selected_terms = terms[:4]
        fetched = 0
        skipped = 0
        for term in selected_terms:
            for subject in settings.subjects:
                if snapshot.has_roster(term, subject):
                    skipped += 1
                    continue
                try:
                    raw = await roster.fetch_subject(term, subject)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 404:
                        raise
                    raw = RawRosterResponse(term=term, subject=subject)  # no classes that term
                snapshot.save_roster(term, subject, raw)
                fetched += 1
        print(
            f"Ingestion complete: {fetched} fetched, {skipped} resumed, "
            f"{len(selected_terms)} terms, {len(settings.subjects)} subjects"
        )


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
