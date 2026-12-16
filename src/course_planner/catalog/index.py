import json
import sqlite3
from pathlib import Path
from typing import Protocol

from course_planner.catalog.snapshot import SnapshotStore
from course_planner.catalog.store import IndexBuildSummary


class TextEmbedding(Protocol):
    def embed(self, documents: list[str]) -> list[list[float]]: ...


class IndexBuilder:
    def __init__(
        self,
        snapshot: SnapshotStore,
        index_dir: Path,
        embedder: TextEmbedding,
        embedding_model: str,
    ) -> None:
        self.snapshot = snapshot
        self.index_dir = index_dir
        self.embedder = embedder
        self.embedding_model = embedding_model

    def build(self) -> IndexBuildSummary:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        db_path = self.index_dir / "catalog.sqlite3"
        if db_path.exists():
            db_path.unlink()
        connection = sqlite3.connect(db_path)
        connection.executescript(
            """
            CREATE TABLE catalog_meta (term TEXT PRIMARY KEY);
            CREATE TABLE courses (
                code TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
                learning_outcomes TEXT NOT NULL, credits_min INTEGER NOT NULL,
                credits_max INTEGER NOT NULL, prerequisite_text TEXT NOT NULL,
                corequisite_text TEXT NOT NULL, forbidden_overlaps TEXT NOT NULL,
                when_offered TEXT NOT NULL, terms_offered TEXT NOT NULL,
                distribution_categories TEXT NOT NULL, roster_url TEXT NOT NULL,
                subject TEXT NOT NULL
            );
            CREATE TABLE rules (
                course TEXT NOT NULL, kind TEXT NOT NULL,
                rule_json TEXT NOT NULL, PRIMARY KEY(course, kind)
            );
            CREATE VIRTUAL TABLE course_fts USING fts5(
                code UNINDEXED, title, description, learning_outcomes
            );
            """
        )
        courses = list(self.snapshot.iter_courses())
        documents: list[str] = []
        for course in courses:
            connection.execute(
                """INSERT INTO courses VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    course.code,
                    course.title,
                    course.description,
                    json.dumps(list(course.learning_outcomes)),
                    course.credits_min,
                    course.credits_max,
                    course.prerequisite_text,
                    course.corequisite_text,
                    json.dumps(list(course.forbidden_overlaps)),
                    course.when_offered,
                    json.dumps(list(course.terms_offered)),
                    json.dumps(list(course.distribution_categories)),
                    course.roster_url,
                    course.subject,
                ),
            )
            connection.execute(
                """
                INSERT INTO course_fts(code, title, description, learning_outcomes)
                VALUES (?, ?, ?, ?)
                """,
                (course.code, course.title, course.description, " ".join(course.learning_outcomes)),
            )
            documents.append(f"{course.code} {course.title} {course.description}")
        terms = sorted({term for course in courses for term in course.terms_offered})
        connection.executemany(
            "INSERT INTO catalog_meta(term) VALUES (?)", ((term,) for term in terms)
        )

        rules = self.snapshot.load_rules()
        for rule in rules:
            connection.execute(
                "INSERT OR REPLACE INTO rules(course, kind, rule_json) VALUES (?, ?, ?)",
                (rule.course, rule.kind, rule.model_dump_json()),
            )
        connection.commit()
        connection.close()

        vectors = self.embedder.embed(documents) if documents else []
        chroma_path = self.index_dir / "chroma"
        chroma_path.mkdir(parents=True, exist_ok=True)
        try:
            import chromadb
            from chromadb.config import Settings

            client = chromadb.PersistentClient(
                path=str(chroma_path),
                settings=Settings(anonymized_telemetry=False),
            )
            collection = client.get_or_create_collection(
                "courses",
                metadata={"hnsw:space": "cosine", "embedding_model": self.embedding_model},
            )
            if courses:
                collection.upsert(
                    ids=[course.code for course in courses],
                    embeddings=vectors,  # type: ignore[arg-type]
                    documents=documents,
                    metadatas=[
                        {
                            "subject": course.subject,
                            "level": (int(course.code.rsplit(" ", 1)[1]) // 1000) * 1000,
                            "credits_min": course.credits_min,
                            "credits_max": course.credits_max,
                            "terms_offered": ",".join(course.terms_offered),
                        }
                        for course in courses
                    ],
                )
        except ImportError:
            pass

        return IndexBuildSummary(
            courses=len(courses),
            rules=len(rules),
            sqlite_path=str(db_path),
            chroma_path=str(chroma_path),
            embedding_model=self.embedding_model,
        )


def check_embedding_model(index_dir: Path, expected: str) -> bool:
    metadata_path = index_dir / "embedding_model.txt"
    if not metadata_path.is_file():
        return True
    return metadata_path.read_text(encoding="utf-8").strip() == expected
