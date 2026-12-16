# U1 Catalog Data - Implementation Summary

**Stage**: CONSTRUCTION - Code Generation
**Owner**: Addis Sahle
**Stories**: US-3.1, US-10.1

## Files Created

### Source
- `src/course_planner/config.py`
- `src/course_planner/catalog/codes.py`
- `src/course_planner/catalog/snapshot.py`
- `src/course_planner/catalog/roster.py`
- `src/course_planner/catalog/store.py`
- `src/course_planner/catalog/index.py`
- `src/course_planner/catalog/search.py`
- `src/course_planner/catalog/grounding.py`
- `src/course_planner/catalog/__init__.py`

### Scripts
- `scripts/ingest_roster.py`
- `scripts/build_index.py`

### Tests and Fixtures
- `tests/unit/catalog/`
- `tests/property/catalog/`
- `tests/fixtures/snapshot/rosters/FA26/` with 30 representative courses across the 8 core subjects

## Verification

- 298 tests passed.
- Ruff passed.
- Mypy passed for 26 deterministic source files.
- Catalog and configuration coverage: 91%.
- Hypothesis property tests cover normalization and RRF merge.

## Story Traceability

- US-3.1: catalog lookup, level filtering, hybrid search merge, grounding filter.
- US-10.1: snapshot save/resume, roster throttling and retry, SQLite/FTS5 index build, Chroma collection metadata.

## Extension Compliance

- **PBT**: course-code normalization, malformed-code rejection, RRF uniqueness, and snapshot round-trip behavior are tested.
- **Security**: course codes are allowlisted, SQLite reads use parameterized queries, profile content is not logged, and unknown course codes are dropped.
- **Resiliency**: runtime reads use the local snapshot; roster calls have 1-second throttling, 10-second timeouts, fixed retries, and resume support; index-model mismatches are detectable.
