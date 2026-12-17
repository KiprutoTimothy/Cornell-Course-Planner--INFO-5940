# Build Instructions

## Prerequisites

- Python 3.12.12
- uv 0.9.21
- Docker Engine and Docker Compose v2 for the container build
- Ollama with the configured model (`qwen3:8b`) to run the app or the live evaluation; not needed for the automated tests

## Install and configure

```bash
cp .env.example .env
uv sync --frozen --all-groups
```

The automated test suite needs no model service: tests use `create_app()` (fake services) or the real services with a scripted model.

## Run locally

The served app uses the real services (U1 catalog and search, U2 prerequisites, U3 planner, U4 agent). It needs the catalog index and a running model:

```bash
uv run python scripts/build_index.py     # once: build data/index (SQLite + Chroma) from the committed snapshot
ollama serve                             # the model runtime; pull the model in .env first
uv run uvicorn --factory course_planner.web.main:create_production_app --host 127.0.0.1 --port 8000
```

The roster snapshot and prerequisite rules are committed in `data/snapshot`. To refresh them, run `uv run python scripts/ingest_roster.py`, then `uv run python scripts/parse_rules.py`, before building the index. Outside Docker, set `LLM_BASE_URL=http://localhost:11434/v1`: the `.env` default `host.docker.internal` resolves only inside the container.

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

Verified on 2026-12-17: 573 passed, 3 deselected (`llm` marker), with 94.4% total coverage. The CI-specific catalog, prerequisite, and planner coverage floors are 90%; their coverage was 92%, 99%, and 98%. `mypy src` is clean (76 files). `ruff check .` fails with 13 errors, all in `demo/record.py` (known deviation D-8); `ruff check src tests scripts` is clean. CI also runs the locked dependency audit; see [security-test-instructions.md](./security-test-instructions.md) for its current blocking findings.

## Troubleshooting

- If dependencies are missing, rerun `uv sync --frozen --all-groups`.
- If `.env` is absent, copy `.env.example`; do not commit real API keys.
- If Docker Compose cannot reach a local Ollama service, verify Ollama is running and that the configured host URL is reachable from the container. `GET /health/deep` reports the model, SQLite and Chroma status.
- If every live call fails with a model-unavailable error outside Docker, check `LLM_BASE_URL` (see above).
