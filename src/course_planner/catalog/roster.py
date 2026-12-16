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
        response = await self._throttled_get(f"{self.base_url}/config/terms.json")
        payload: Any = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("unexpected terms response")
        terms = [str(item) for item in payload["data"] if isinstance(item, str)]
        season_order = {"SP": 0, "SU": 1, "FA": 2}

        def sort_key(term: str) -> tuple[int, int]:
            match = re.fullmatch(r"(SP|SU|FA)(\d{2})", term)
            if match is None:
                return (0, 0)
            return (int(match.group(2)), season_order[match.group(1)])

        return sorted(set(terms), key=sort_key, reverse=True)

    async def fetch_subject(self, term: str, subject: str) -> RawRosterResponse:
        url = f"{self.base_url}/search/classes.json?roster={term}&subject={subject}"
        response = await self._throttled_get(url)
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("unexpected roster response")
        return RawRosterResponse(term=term, subject=subject, classes=payload["data"])
