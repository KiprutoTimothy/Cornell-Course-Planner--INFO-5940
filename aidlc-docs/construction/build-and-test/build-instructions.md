# Build Instructions

## Prerequisites

- Python 3.12.12
- uv 0.9.21
- Docker Engine and Docker Compose v2 for the container build
- Ollama with the configured model only when testing future real U4-backed journeys

## Install and configure

```bash
cp .env.example .env
uv sync --frozen --all-groups
```

The automated test suite needs no model service: tests use `create_app()` (fake services) or the real services with a scripted model.

## Run locally

The served app uses the real services (U1 catalog and search, U2 prerequisites, U3 planner, U4 agent). It needs the catalog index and a running model:

```bash
uv run python scripts/ingest_roster.py   # once: download the roster snapshot
uv run python scripts/build_index.py     # once: build data/index (SQLite + Chroma)
ollama serve                             # the model runtime; pull the model in .env first
uv run uvicorn --factory course_planner.web.main:create_production_app --host 127.0.0.1 --port 8000
```

Startup stops with build instructions if `data/index` is missing. To run the web shell without an index or a model, set `COURSE_PLANNER_FAKE_SERVICES=1`; all responses are then labeled development fixtures, not plans.

Open `http://127.0.0.1:8000`. Stop the foreground server with Ctrl+C.

## Build the container

```bash
docker compose build
docker compose up
```

Compose binds the application to `127.0.0.1:8000`. Stop it with Ctrl+C, then run `docker compose down`. The local Docker image build, `docker compose config --quiet`, and a temporary container `/health` smoke test passed on 2026-12-16.

## Build verification

```bash
uv run ruff check .
uv run ruff format --check src/course_planner/web src/course_planner/evaluation tests
uv run mypy src
HYPOTHESIS_PROFILE=ci uv run pytest -m "not llm" \
  --cov=course_planner --cov-report=term --cov-fail-under=70 -q
```

The verified run passed 336 tests with 95.42% total coverage. The CI-specific catalog, prerequisite, and planner coverage floors are 90%; their verified coverage was 91%, 99%, and 98%, respectively. CI also runs the locked dependency audit; see [security-test-instructions.md](./security-test-instructions.md) for its current blocking findings.

## Troubleshooting

- If dependencies are missing, rerun `uv sync --frozen --all-groups`.
- If `.env` is absent, copy `.env.example`; do not commit real API keys.
- If Docker Compose cannot reach a local Ollama service, verify Ollama is running and that the configured host URL is reachable from the container. Real U4 flows remain unavailable until U4 is integrated.
