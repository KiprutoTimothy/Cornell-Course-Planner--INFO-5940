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
