from pathlib import Path

from course_planner.catalog.embedding import FastEmbedder
from course_planner.catalog.index import IndexBuilder
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.config import get_settings


def main() -> None:
    settings = get_settings()
    snapshot = SnapshotStore(Path("data/snapshot"))
    index_dir = Path("data/index")
    embedder = FastEmbedder(settings.embedding_model)
    summary = IndexBuilder(
        snapshot=snapshot,
        index_dir=index_dir,
        embedder=embedder,
        embedding_model=settings.embedding_model,
    ).build()
    print(
        f"Built catalog index: {summary.courses} courses, "
        f"{summary.rules} rules, model={summary.embedding_model}"
    )


if __name__ == "__main__":
    main()
