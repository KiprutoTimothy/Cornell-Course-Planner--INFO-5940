from pathlib import Path

from course_planner.catalog.grounding import GroundingCheck
from course_planner.catalog.index import IndexBuilder
from course_planner.catalog.search import rrf_merge
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.catalog.store import CatalogStore


class FakeEmbedder:
    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in documents]


def test_rrf_merge_deduplicates_and_sorts(tmp_path: Path) -> None:
    del tmp_path
    assert rrf_merge(["CS 2110", "CS 4780"], ["CS 4780", "MATH 2940"])[:2] == [
        "CS 4780",
        "CS 2110",
    ]


def test_grounding_drops_unknown_codes(tmp_path: Path) -> None:
    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    index_dir = tmp_path / "index"
    IndexBuilder(snapshot, index_dir, FakeEmbedder(), "test-model").build()
    grounding = GroundingCheck(CatalogStore(index_dir / "catalog.sqlite3"))
    result = grounding.filter_codes(["CS 4780", "FAKE 9999", "CS4780"], "test")
    assert result.kept == ("CS 4780",)
    assert result.dropped == ("FAKE 9999",)


def test_hybrid_search_level_filter_runs_on_real_chroma(tmp_path: Path) -> None:
    """Chroma accepts one operator per expression; the level range must use "$and"."""
    import chromadb
    from chromadb.config import Settings

    from course_planner.catalog.search import HybridSearch

    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    index_dir = tmp_path / "index"
    IndexBuilder(snapshot, index_dir, FakeEmbedder(), "test-model").build()
    client = chromadb.PersistentClient(
        path=str(index_dir / "chroma"), settings=Settings(anonymized_telemetry=False)
    )
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    search = HybridSearch(catalog, client.get_collection("courses"), FakeEmbedder())
    hits = search.query("machine learning", top_k=5, min_level=4000, max_level=4999)
    assert hits
    assert all(4000 <= int(hit.code.rsplit(" ", 1)[1]) <= 4999 for hit in hits)


def test_keyword_search_accepts_punctuation_in_text(tmp_path: Path) -> None:
    """FTS5 syntax characters in a skill name ("problem-solving") must not break search."""
    from course_planner.catalog.search import HybridSearch, fts_query

    assert fts_query('problem-solving: "C++"') == '"problem" OR "solving" OR "c"'
    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    index_dir = tmp_path / "index"
    IndexBuilder(snapshot, index_dir, FakeEmbedder(), "test-model").build()
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    search = HybridSearch(catalog, None, object())  # type: ignore[arg-type]  # keyword only
    assert search.query("problem-solving", top_k=5, min_level=1000, max_level=4999) is not None
    assert search.query("---", top_k=5, min_level=1000, max_level=4999) == []
