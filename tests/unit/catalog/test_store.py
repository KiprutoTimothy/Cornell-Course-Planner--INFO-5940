from pathlib import Path

from course_planner.catalog.index import IndexBuilder
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.catalog.store import CatalogStore


class FakeEmbedder:
    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in documents]


def test_store_reads_fixture_snapshot(tmp_path: Path) -> None:
    fixture_root = Path("tests/fixtures/snapshot")
    index_dir = tmp_path / "index"
    summary = IndexBuilder(
        SnapshotStore(fixture_root),
        index_dir,
        FakeEmbedder(),
        "test-model",
    ).build()
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    assert summary.courses == 30
    assert catalog.has_course("CS 4780")
    assert catalog.get_course("CS 4780").title.startswith("Machine Learning")
    assert catalog.offering_terms("CS 4780") == ["FA25", "FA26"]
    assert catalog.subjects() >= {"CS", "MATH", "INFO"}
    assert catalog.latest_term() == "FA26"
