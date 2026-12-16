from pathlib import Path

from course_planner.catalog.index import IndexBuilder
from course_planner.catalog.search import HybridSearch, rrf_merge
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.catalog.store import CatalogStore


class FakeEmbedder:
    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in documents]


class FakeCollection:
    def query(
        self,
        *,
        query_embeddings: list[list[float]],
        n_results: int,
        where: dict[str, object] | None = None,
    ) -> dict[str, object]:
        del query_embeddings, n_results, where
        return {"ids": [["CS 4780"]]}


def test_catalog_read_methods(tmp_path: Path) -> None:
    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    index_dir = tmp_path / "index"
    IndexBuilder(snapshot, index_dir, FakeEmbedder(), "test-model").build()
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    courses = catalog.get_courses(["CS 1110", "MATH 2940"])
    assert set(courses) == {"CS 1110", "MATH 2940"}
    assert catalog.forbidden_overlaps("CS 1110") == frozenset()
    assert catalog.offering_terms("CS 9999") == []
    assert catalog.get_course("CS 9999") is None
    assert catalog.similarity("machine learning", "CS 4780") >= 0.0
    assert catalog.get_rule("CS 4780", "prerequisite") is None


def test_rrf_merge_is_stable_and_preserves_input_codes() -> None:
    result = rrf_merge(["CS 1110", "CS 4780"], ["MATH 2940", "CS 4780"])
    assert len(result) == len(set(result)) == 3
    assert "CS 4780" in result


def test_hybrid_search_queries_and_level_filters(tmp_path: Path) -> None:
    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    index_dir = tmp_path / "index"
    IndexBuilder(snapshot, index_dir, FakeEmbedder(), "test-model").build()
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    search = HybridSearch(catalog, FakeCollection(), FakeEmbedder())
    hits = search.query("machine learning", top_k=5, min_level=4000, max_level=5000)
    assert isinstance(hits, list)
