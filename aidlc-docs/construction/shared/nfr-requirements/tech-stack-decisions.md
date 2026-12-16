# Shared Tech Stack Decisions

**Stage**: CONSTRUCTION - NFR Requirements
**Scope**: All units
**Base**: `docs/technical-environment.md` is binding (requirements section 12, C3:A). This document confirms it for Construction and records the decisions made in this stage. No library is added.

---

## 1. Confirmed Stack

| Layer | Choice | Rationale (short) |
|---|---|---|
| Language | Python 3.12 | Team expertise; all libraries support it |
| Packages | uv with committed `uv.lock` | One tool, reproducible on 5 laptops |
| Web | FastAPI, Uvicorn, Jinja2, HTMX (vendored) | Server-rendered, no JS build, strict CSP |
| Data validation | Pydantic 2, pydantic-settings | One validation layer for input, LLM output, and config |
| Agent | LangGraph 1.x, langchain-core, langchain-openai | Explicit state graph; one OpenAI-compatible client for Ollama or a hosted model |
| LLM runtime | Ollama on the host; `qwen3:8b` primary, `qwen3:4b` fallback by configuration | Zero cost (NFR-8.1); tool calling |
| Embeddings | FastEmbed `BAAI/bge-small-en-v1.5` | ONNX, no PyTorch; also used for avoid-topic similarity (U3 F3:A) |
| Storage | SQLite with FTS5; Chroma (cosine) | Local, no server; cosine space gives the 0 to 1 similarity used by NFR-S-ACC-1 |
| Retries | tenacity | Fixed attempts and backoff |
| Sessions | In-memory dict and LangGraph `InMemorySaver` | No student data on disk |
| Tests | pytest, Hypothesis 6.x, pytest-cov | PBT-09 |
| Quality | ruff, mypy, pip-audit, GitHub Actions | NFR-4.6, CI gates |
| Container | Docker with pinned base image; Ollama outside the container | NFR-6.1 |

## 2. Decisions Made in This Stage

| ID | Decision | Answer |
|---|---|---|
| TSD-1 | New settings in `Settings` and `.env.example`: `PLACEMENT_RETRIES` (default 2, range 0 to 3), `AVOID_SIMILARITY_THRESHOLD` (default 0.7, range 0.0 to 1.0, calibrated per NFR-S-ACC-1), `MAX_SESSIONS` (default 21) | F2:B, Q9:A, Q7 |
| TSD-2 | Timing tests for deterministic code use plain `time.perf_counter` in pytest, with no new dependency | Q4:A |
| TSD-3 | No credit-limit data file; no new data file format | Q10:C, F4:A |
| TSD-4 | A git tag `demo` marks the demo build | F3:A |
| TSD-5 | Performance budget is provisional until the Unit 0 spike; no stack change is made before the spike | Q2:A |

## 3. Open Items From This Stage

| Item | Owner | Due |
|---|---|---|
| Run the Unit 0 spike and replace the provisional budget | Revanth | Before wave 2 |
| Add `similarity(text, code)` and latest snapshot term to `CatalogStore` | Addis | U1 Code Generation |
| Calibrate `AVOID_SIMILARITY_THRESHOLD` | Erick, Addis | Build and Test |
| Update `docs/technical-environment.md` Configuration table with TSD-1 settings | Revanth | Contracts step |
