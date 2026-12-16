# U1 Catalog Data Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation Part 1
**Unit**: U1 Catalog Data
**Owner**: Addis Sahle
**Status**: Approved 2026-12-16
**Stories**: US-3.1, US-10.1
**Source artifacts**:
- `aidlc-docs/inception/application-design/unit-of-work.md`
- `aidlc-docs/inception/application-design/unit-of-work-story-map.md`
- `aidlc-docs/inception/application-design/component-methods.md`
- `aidlc-docs/inception/application-design/components.md`
- `aidlc-docs/inception/user-stories/stories.md`
- `aidlc-docs/inception/requirements/requirements.md`
- `docs/technical-environment.md`

## Unit Context

U1 provides the course data every other unit consumes. It owns C1 Settings and C2-C8:

- C1 Settings
- C2 Roster Client
- C3 Snapshot Store
- C4 Index Builder
- C5 Catalog Store
- C6 Course Codes
- C7 Hybrid Search
- C8 Grounding Check

U1 also owns `scripts/ingest_roster.py`, `scripts/build_index.py`, and the shared fixture catalog.

## Dependencies

- U1 module code does not import U2 or U4.
- `ingest_roster.py` may call U2 parser/check contracts and U4 ingestion parser, but those implementation units are not generated here.
- U1 consumes its own settings and catalog interfaces.
- U2 and U3 will consume `CatalogStore`, `CourseCode` helpers, and the fixture catalog after U1 is complete.

## Generation Steps

### Step 1: Project and test setup
- [x] Create `pyproject.toml` for Python 3.12, `uv`, pytest, Hypothesis, pytest-cov, Ruff, mypy, and approved runtime dependencies.
- [x] Create `.gitignore`, `.env.example`, `src/course_planner/__init__.py`, `tests/`, and `scripts/`.
- [x] Configure test, coverage, Ruff, and mypy settings.
- [x] Add a minimal project smoke test.

### Step 2: Implement C1 Settings
- [x] Create `src/course_planner/config.py`.
- [x] Implement all approved settings from the technical environment.
- [x] Implement `active_model`, settings validation, startup-safe failures, and `get_settings()`.
- [x] Add unit tests for defaults, fallback selection, and invalid values.

### Step 3: Implement C6 Course Codes
- [x] Create `src/course_planner/catalog/codes.py`.
- [x] Implement normalization, list parsing, free-text extraction, level derivation, and `InvalidCourseCodeError.public_message`.
- [x] Enforce the `^[A-Z]{2,5} \d{4}$` format and a maximum of 80 pasted codes.
- [x] Add example tests and Hypothesis normalization/idempotence properties.

### Step 4: Implement C3 snapshot and C2 roster data access
- [x] Create snapshot Pydantic records and `src/course_planner/catalog/snapshot.py`.
- [x] Implement committed snapshot save/load operations and resume support.
- [x] Create `src/course_planner/catalog/roster.py`.
- [x] Implement throttled asynchronous roster fetches, 10-second timeouts, fixed retries, and resumable subject fetches.
- [x] Add unit tests with a mocked HTTP client and a temporary snapshot.

### Step 5: Implement C5 Catalog Store
- [x] Create `src/course_planner/catalog/store.py`.
- [x] Implement SQLite reads for course lookup, course sets, offering terms, rules, forbidden overlaps, and subjects.
- [x] Use parameterized queries only.
- [x] Create `get_catalog()` as a FastAPI-compatible dependency.
- [x] Add unit tests against an in-memory or temporary SQLite database.

### Step 6: Implement C4 Index Builder
- [x] Create `src/course_planner/catalog/index.py`.
- [x] Implement SQLite schema creation and FTS5 population.
- [x] Implement Chroma collection creation with explicit FastEmbed vectors and collection metadata.
- [x] Implement the embedding-model startup mismatch check.
- [x] Add focused tests using temporary directories and fake embedders/collections where appropriate.

### Step 7: Implement C7 Hybrid Search
- [x] Create `src/course_planner/catalog/search.py`.
- [x] Implement FTS5 keyword ranking, vector ranking, reciprocal-rank-fusion merging, level filtering, and vector-hit SQLite rechecking.
- [x] Implement a pure `rrf_merge(*ranked, k=60)`.
- [x] Add example tests and Hypothesis properties for stable, unique, ranked fusion output.

### Step 8: Implement C8 Grounding Check
- [x] Create `src/course_planner/catalog/grounding.py`.
- [x] Implement catalog-backed code filtering and structured fabrication-event logging.
- [x] Ensure unknown codes are dropped and no profile content or student text is logged.
- [x] Add unit tests for known, unknown, duplicate, and empty code inputs.

### Step 9: Build scripts and fixture catalog
- [x] Add `scripts/ingest_roster.py` for snapshot refresh and resume behavior.
- [x] Add `scripts/build_index.py` that rebuilds SQLite, FTS5, and Chroma in one command.
- [x] Add `tests/fixtures/snapshot/` with enough course records for U1-U5 integration tests.
- [x] Include representative level, subject, offering, and prerequisite cases.
- [x] Add script-level smoke tests using fixtures rather than the network.

### Step 10: Verification and documentation
- [x] Run Ruff, mypy for deterministic modules, pytest, Hypothesis tests, and pytest-cov.
- [x] Target at least 90% line coverage for `src/course_planner/catalog`.
- [x] Add `aidlc-docs/construction/u1-catalog-data/code/implementation-summary.md`.
- [x] Record PBT, security, and resiliency compliance in the summary.

## PBT Requirements

- Course-code normalization is idempotent.
- `normalize_course_codes` never returns malformed codes.
- `rrf_merge` returns no duplicate course codes.
- Every RRF input code appears in the output if it is present in at least one ranking.
- Snapshot serialization and deserialization is lossless for valid Pydantic records.

## Extension Compliance at Planning

- Security: local-only data, parameterized SQL, input bounds, no secrets or profile content in logs, and generic failures.
- Resiliency: local snapshot is the runtime source of truth, roster calls have timeout/throttle/retry/resume behavior, and startup index mismatches fail clearly.
- PBT: full Hypothesis coverage is planned for course-code normalization, RRF merge, and snapshot round trips.
