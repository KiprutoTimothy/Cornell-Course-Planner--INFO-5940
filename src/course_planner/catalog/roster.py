import asyncio
import re
import time
from typing import Any

import httpx

from course_planner.catalog.snapshot import RawRosterResponse

__all__ = ["RawRosterResponse", "RosterClient"]


class RosterClient:
    def __init__(self, base_url: str, http: httpx.AsyncClient, min_interval_s: float = 1.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.min_interval_s = min_interval_s
        self._last_request = 0.0

    async def _throttled_get(self, url: str) -> httpx.Response:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_interval_s:
            await asyncio.sleep(self.min_interval_s - elapsed)
        for attempt in range(3):
            try:
                response = await self.http.get(url, timeout=10.0)
                response.raise_for_status()
                self._last_request = time.monotonic()
                return response
            except httpx.HTTPError:
                if attempt == 2:
                    raise
                await asyncio.sleep(0.25 * (attempt + 1))
        raise RuntimeError("unreachable")

    async def list_terms(self) -> list[str]:
        """Fall and spring terms, newest first (the planner uses only SP and FA terms).

        The Class Roster API lists terms at `/config/rosters.json` as `data.rosters[].slug`.
        """
        response = await self._throttled_get(f"{self.base_url}/config/rosters.json")
        payload: Any = response.json()
        data = payload.get("data") if isinstance(payload, dict) else None
        items = data.get("rosters") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("unexpected terms response")
        terms = [
            str(item.get("slug") if isinstance(item, dict) else item)
            for item in items
            if isinstance(item, (dict, str))
        ]
        season_order = {"SP": 0, "FA": 2}

        def sort_key(term: str) -> tuple[int, int]:
            match = re.fullmatch(r"(SP|FA)(\d{2})", term)
            assert match is not None
            return (int(match.group(2)), season_order[match.group(1)])

        planned = {t for t in terms if re.fullmatch(r"(SP|FA)\d{2}", t)}
        return sorted(planned, key=sort_key, reverse=True)

    async def fetch_subject(self, term: str, subject: str) -> RawRosterResponse:
        url = f"{self.base_url}/search/classes.json?roster={term}&subject={subject}"
        response = await self._throttled_get(url)
        payload = response.json()
        data = payload.get("data") if isinstance(payload, dict) else None
        classes = data.get("classes") if isinstance(data, dict) else data  # real API: data.classes
        if not isinstance(classes, list):
            raise ValueError("unexpected roster response")
        return RawRosterResponse(term=term, subject=subject, classes=classes)
