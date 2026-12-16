import re
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from course_planner.catalog.codes import normalize_course_code
from course_planner.prereq import RuleKind, StoredRule


class Course(BaseModel):
    code: str
    title: str
    description: str = ""
    learning_outcomes: tuple[str, ...] = ()
    credits_min: int = 0
    credits_max: int = 0
    prerequisite_text: str = ""
    corequisite_text: str = ""
    forbidden_overlaps: tuple[str, ...] = ()
    when_offered: str = ""
    terms_offered: tuple[str, ...] = ()
    distribution_categories: tuple[str, ...] = ()
    roster_url: str = ""
    subject: str = ""

    @property
    def similarity_text(self) -> str:
        return f"{self.title} {self.description}".strip()


class IndexBuildSummary(BaseModel):
    courses: int
    rules: int
    sqlite_path: str
    chroma_path: str
    embedding_model: str


class CatalogStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def has_course(self, code: str) -> bool:
        code = normalize_course_code(code)
        with self._connect() as connection:
            row = connection.execute("SELECT 1 FROM courses WHERE code = ?", (code,)).fetchone()
        return row is not None

    def get_course(self, code: str) -> Course | None:
        code = normalize_course_code(code)
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM courses WHERE code = ?", (code,)).fetchone()
        return self._course_from_row(row) if row else None

    def get_courses(self, codes: Iterable[str]) -> dict[str, Course]:
        normalized = list(dict.fromkeys(normalize_course_code(code) for code in codes))
        if not normalized:
            return {}
        placeholders = ",".join("?" for _ in normalized)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM courses WHERE code IN ({placeholders})", normalized
            ).fetchall()
        return {row["code"]: course for row in rows if (course := self._course_from_row(row))}

    def offering_terms(self, code: str) -> list[str]:
        code = normalize_course_code(code)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT terms_offered FROM courses WHERE code = ?", (code,)
            ).fetchone()
        if row is None:
            return []
        import json

        return list(json.loads(row["terms_offered"]))

    def get_rule(self, code: str, kind: RuleKind) -> StoredRule | None:
        code = normalize_course_code(code)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT rule_json FROM rules WHERE course = ? AND kind = ?", (code, kind)
            ).fetchone()
        if row is None:
            return None
        import json

        return StoredRule.model_validate(json.loads(row["rule_json"]))

    def forbidden_overlaps(self, code: str) -> frozenset[str]:
        code = normalize_course_code(code)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT forbidden_overlaps FROM courses WHERE code = ?", (code,)
            ).fetchone()
        if row is None:
            return frozenset()
        import json

        return frozenset(
            normalize_course_code(item) for item in json.loads(row["forbidden_overlaps"])
        )

    def subjects(self) -> frozenset[str]:
        with self._connect() as connection:
            rows = connection.execute("SELECT DISTINCT subject FROM courses").fetchall()
        return frozenset(str(row["subject"]) for row in rows)

    def similarity(self, text: str, code: str) -> float:
        course = self.get_course(code)
        if course is None:
            return 0.0
        left = set(text.lower().split())
        right = set(course.similarity_text.lower().split())
        if not left or not right:
            return 0.0
        return len(left & right) / len(left | right)

    def latest_term(self) -> str:
        with self._connect() as connection:
            rows = connection.execute("SELECT term FROM catalog_meta").fetchall()
        terms = [str(row["term"]) for row in rows]
        if not terms:
            return ""
        season_order = {"SP": 0, "SU": 1, "FA": 2}

        def sort_key(term: str) -> tuple[int, int]:
            match = re.fullmatch(r"(SP|SU|FA)(\d{2})", term)
            if match is None:
                return (0, 0)
            return (int(match.group(2)), season_order[match.group(1)])

        return max(terms, key=sort_key)

    def _course_from_row(self, row: sqlite3.Row) -> Course:
        import json

        return Course(
            code=row["code"],
            title=row["title"],
            description=row["description"],
            learning_outcomes=tuple(json.loads(row["learning_outcomes"])),
            credits_min=row["credits_min"],
            credits_max=row["credits_max"],
            prerequisite_text=row["prerequisite_text"],
            corequisite_text=row["corequisite_text"],
            forbidden_overlaps=tuple(json.loads(row["forbidden_overlaps"])),
            when_offered=row["when_offered"],
            terms_offered=tuple(json.loads(row["terms_offered"])),
            distribution_categories=tuple(json.loads(row["distribution_categories"])),
            roster_url=row["roster_url"],
            subject=row["subject"],
        )


def get_catalog() -> CatalogStore:
    return CatalogStore(Path("data/index/catalog.sqlite3"))
