"""Composition root: build U1, U2 and U4 once at startup and hand them to the web layer.

U4 swap-in steps 1 to 5 (construction/u4-agent/code/code-summary.md section 4): U1's settings,
store, search and grounding; U2's `build_chain` and `build_checklist`; U4's gateway, skill
mapper and services. Nothing here holds student data; sessions stay in the web Session Store.
"""

import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

from course_planner.agent import (
    GraphDeps,
    LLMGateway,
    SkillMapper,
    chain_builder_from,
    from_settings,
    load_reviewed,
)
from course_planner.agent import services as u4
from course_planner.agent.gateway import ModelFactory
from course_planner.catalog import CatalogStore, GroundingCheck, GroundingResult, HybridSearch
from course_planner.catalog.embedding import FastEmbedder
from course_planner.catalog.index import check_embedding_model
from course_planner.catalog.search import Collection
from course_planner.config import Settings
from course_planner.prereq import build_chain, build_checklist
from course_planner.web import dependencies as deps
from course_planner.web.real_services import (
    RealCareerService,
    RealExportService,
    RealHealthService,
    RealPlanningService,
    RealProfileService,
    RealRevisionService,
)

DEFAULT_INDEX_DIR = Path("data/index")
INDEX_MISSING = (
    "The catalog index is missing at {path}. Build it first: "
    "`uv run python scripts/ingest_roster.py` then `uv run python scripts/build_index.py`."
)


class Embedder(Protocol):
    def embed(self, documents: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class CourseHit:
    """A U1 search hit with the course fields U4's `SearchPort` reads."""

    code: str
    title: str
    credits_max: int
    roster_url: str


class CatalogSearch:
    """U1 `HybridSearch` returns codes and scores; U4 also reads title, credits and link."""

    def __init__(self, search: HybridSearch, catalog: CatalogStore) -> None:
        self._search = search
        self._catalog = catalog

    def query(self, text: str, top_k: int, min_level: int, max_level: int) -> list[CourseHit]:
        hits = self._search.query(text, top_k, min_level, max_level)
        courses = self._catalog.get_courses(h.code for h in hits)
        return [
            CourseHit(c.code, c.title, c.credits_max, c.roster_url)
            for h in hits
            if (c := courses.get(h.code)) is not None
        ]


def open_collection(index_dir: Path) -> Collection:
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    client = chromadb.PersistentClient(
        path=str(index_dir / "chroma"), settings=ChromaSettings(anonymized_telemetry=False)
    )
    return cast(Collection, client.get_collection("courses"))  # structural match at runtime


@dataclass(frozen=True)
class RealServices:
    profile: RealProfileService
    career: RealCareerService
    planning: RealPlanningService
    revision: RealRevisionService
    export: RealExportService
    health: RealHealthService
    gateway: LLMGateway
    core: "Core"

    def overrides(self) -> Mapping[Callable[..., object], Callable[..., object]]:
        """FastAPI dependency overrides for `create_app(..., fake_service_mode=False)`."""
        return {
            deps.get_profile_service: lambda: self.profile,
            deps.get_career_service: lambda: self.career,
            deps.get_planning_service: lambda: self.planning,
            deps.get_revision_service: lambda: self.revision,
            deps.get_export_service: lambda: self.export,
            deps.get_health_service: lambda: self.health,
        }

    async def warm_up(self) -> None:
        """LC-6: load the model once; health shows "warming up" until it answers. Never raises."""
        await self.gateway.warm_up()


class CountingGrounding:
    """U1 `GroundingCheck` that also counts dropped (fabricated) codes for the evaluation."""

    def __init__(self, check: GroundingCheck) -> None:
        self._check = check
        self.dropped: list[str] = []

    def filter_codes(self, codes: Iterable[str], source: str) -> GroundingResult:
        result = self._check.filter_codes(codes, source)
        self.dropped.extend(result.dropped)
        return result


@dataclass(frozen=True)
class Core:
    """U1 and U4 objects before the web adapters wrap them (also used by the evaluation)."""

    catalog: CatalogStore
    grounding: CountingGrounding
    gateway: LLMGateway
    profile: u4.ProfileService
    career: u4.CareerService
    planning: u4.PlanningService
    revision: u4.RevisionService
    health: u4.HealthService


def build_core(
    settings: Settings,
    index_dir: Path = DEFAULT_INDEX_DIR,
    *,
    model_factory: ModelFactory | None = None,
    embedder: Embedder | None = None,
    collection: Collection | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Core:
    """Build U1, U2 and U4 once. Tests pass a fake model, embedder and collection."""
    db_path = index_dir / "catalog.sqlite3"
    if not db_path.is_file():
        raise RuntimeError(INDEX_MISSING.format(path=db_path))

    catalog = CatalogStore(db_path)
    coll = collection if collection is not None else open_collection(index_dir)
    search = CatalogSearch(
        HybridSearch(catalog, coll, embedder or FastEmbedder(settings.embedding_model)), catalog
    )
    grounding = CountingGrounding(GroundingCheck(catalog))
    config = from_settings(settings)
    if not config.llm_api_key:
        config = config.model_copy(update={"llm_api_key": "ollama"})  # Ollama ignores the key
    gateway = LLMGateway(config, model_factory, clock)

    graph_deps = GraphDeps(
        gateway=gateway,
        catalog=catalog,
        search=search,
        grounding=grounding,
        chain_builder=chain_builder_from(build_chain, catalog),
        config=config,
    )
    planning = u4.PlanningService(graph_deps)
    mapper = SkillMapper(gateway, load_reviewed(config.reviewed_skills_path), search)
    checks: dict[str, Callable[[], bool]] = {
        "sqlite": lambda: _safe(lambda: catalog.latest_term() != ""),
        "chroma": lambda: _safe(lambda: _count(coll) > 0),
    }
    return Core(
        catalog=catalog,
        grounding=grounding,
        gateway=gateway,
        profile=u4.ProfileService(catalog, build_checklist, catalog.subjects()),
        career=u4.CareerService(mapper),
        planning=planning,
        revision=u4.RevisionService(graph_deps, planning),
        health=u4.HealthService(
            gateway, checks, lambda: check_embedding_model(index_dir, settings.embedding_model)
        ),
    )


def build_services(
    settings: Settings,
    index_dir: Path = DEFAULT_INDEX_DIR,
    *,
    model_factory: ModelFactory | None = None,
    embedder: Embedder | None = None,
    collection: Collection | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> RealServices:
    """The web adapters over `build_core`."""
    core = build_core(
        settings,
        index_dir,
        model_factory=model_factory,
        embedder=embedder,
        collection=collection,
        clock=clock,
    )
    return RealServices(
        profile=RealProfileService(core.profile),
        career=RealCareerService(core.career),
        planning=RealPlanningService(core.planning, core.catalog),
        revision=RealRevisionService(core.revision, core.catalog),
        export=RealExportService(core.catalog),
        health=RealHealthService(core.health),
        gateway=core.gateway,
        core=core,
    )


def _safe(check: Callable[[], bool]) -> bool:
    try:
        return check()
    except Exception:  # a health check reports failure; it never raises
        return False


def _count(collection: object) -> int:
    count: Callable[[], Any] | None = getattr(collection, "count", None)
    return int(count()) if count is not None else 1


__all__: Sequence[str] = [
    "CatalogSearch",
    "Core",
    "CountingGrounding",
    "CourseHit",
    "RealServices",
    "build_core",
    "build_services",
]
