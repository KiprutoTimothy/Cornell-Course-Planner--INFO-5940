import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Protocol

from course_planner.catalog.store import CatalogStore


class SearchHit:
    def __init__(self, code: str, score: float) -> None:
        self.code = code
        self.score = score


class Collection(Protocol):
    def query(
        self,
        *,
        query_embeddings: list[list[float]],
        n_results: int,
        where: dict[str, object] | None = ...,
    ) -> dict[str, object]: ...


class HybridSearch:
    def __init__(self, catalog: CatalogStore, collection: Collection, embedder: object) -> None:
        self.catalog = catalog
        self.collection = collection
        self.embedder = embedder

    def query(
        self,
        text: str,
        top_k: int,
        min_level: int,
        max_level: int,
    ) -> list[SearchHit]:
        keyword: list[str] = []
        db = self.catalog.db_path
        import sqlite3

        match = fts_query(text)
        if match:
            with sqlite3.connect(db) as connection:
                rows = connection.execute(
                    """
                    SELECT code FROM course_fts
                    WHERE course_fts MATCH ?
                    ORDER BY bm25(course_fts)
                    LIMIT ?
                    """,
                    (match, top_k * 3),
                ).fetchall()
                keyword = [str(row[0]) for row in rows]
        embed = getattr(self.embedder, "embed", None)
        vectors = embed([text]) if callable(embed) else []
        vector: list[str] = []
        if vectors:
            result = self.collection.query(
                query_embeddings=vectors,
                n_results=top_k * 3,
                # Chroma allows one operator per expression, so the range needs "$and".
                where={
                    "$and": [{"level": {"$gte": min_level}}, {"level": {"$lte": max_level}}],
                },
            )
            ids = result.get("ids", [])
            if isinstance(ids, list) and ids:
                first_ids = ids[0]
                if isinstance(first_ids, list):
                    vector = [str(code) for code in first_ids]
        merged = rrf_merge(keyword, vector)
        hits: list[SearchHit] = []
        for rank, code in enumerate(merged, start=1):
            if not self.catalog.has_course(code):
                continue
            course = self.catalog.get_course(code)
            if course is None:
                continue
            level = int(course.code.rsplit(" ", 1)[1]) // 1000 * 1000
            if min_level <= level <= max_level:
                hits.append(SearchHit(code, 1.0 / (60 + rank)))
            if len(hits) >= top_k:
                break
        return hits


def fts_query(text: str) -> str:
    """Each word as a quoted FTS5 term, joined by OR.

    Raw text is FTS5 query syntax: "problem-solving" reads as a column filter and fails.
    """
    words = re.findall(r"\w+", text.lower())[:32]
    return " OR ".join(f'"{word}"' for word in dict.fromkeys(words))


def rrf_merge(*ranked: Sequence[str], k: int = 60) -> list[str]:
    scores: dict[str, float] = defaultdict(float)
    for ranking in ranked:
        seen: set[str] = set()
        for rank, code in enumerate(ranking, start=1):
            if code in seen:
                continue
            seen.add(code)
            scores[code] += 1.0 / (k + rank)
    return sorted(scores, key=lambda code: (-scores[code], code))
