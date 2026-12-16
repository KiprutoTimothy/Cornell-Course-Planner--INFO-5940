import logging
import sqlite3
from collections.abc import Iterable

from pydantic import BaseModel

from course_planner.catalog.codes import InvalidCourseCodeError, normalize_course_code
from course_planner.catalog.store import CatalogStore


class GroundingResult(BaseModel):
    kept: tuple[str, ...]
    dropped: tuple[str, ...]


class GroundingCheck:
    def __init__(self, catalog: CatalogStore) -> None:
        self.catalog = catalog
        self.logger = logging.getLogger("course_planner.catalog.grounding")

    def filter_codes(self, codes: Iterable[str], source: str) -> GroundingResult:
        kept: list[str] = []
        dropped: list[str] = []
        for raw in codes:
            import re

            compact = re.sub(r"\s+", " ", raw.strip()).upper()
            compact = re.sub(r"^([A-Z]{2,5})(\d{4})$", r"\1 \2", compact)
            try:
                compact = normalize_course_code(compact)
                exists = self.catalog.has_course(compact)
            except (InvalidCourseCodeError, sqlite3.Error):
                exists = False
            if exists and compact not in kept:
                kept.append(compact)
            elif not exists and compact not in dropped:
                dropped.append(compact)
                self.logger.warning(
                    "Fabricated course code dropped",
                    extra={"event": "fabrication", "source": source},
                )
        return GroundingResult(kept=tuple(kept), dropped=tuple(dropped))
