# U4 to U5 Integration Plan (Build and Test, item 1)

**Stage**: CONSTRUCTION - Build and Test (integration step)
**Requested by**: Timothy, 2026-12-17 ("yes, wire U4's real services into the web app")
**Owners affected**: U5 (Erick) web layer; U4 (Revanth) services used as they are, unchanged

## Context

- U5's web layer (`web/dependencies.py`) defines six service Protocols and returns fakes.
- U4's services (`agent/services/`) take an immutable `SessionState` and return `(new_state, view)` with U4 view models.
- U1's `HybridSearch` returns `SearchHit(code, score)`, while U4's `SearchPort` needs `title`, `credits_max`, `roster_url`.
- The web layer has no ExportService outside the fake.
- The Docker image serves `course_planner.web.app:app`, which is fake mode.

## Decisions

1. **Adapter layer in U5**: new `web/real_services.py` implements the six web Protocols on top of U4. It keeps U4's `SessionState` in the web session, stores the new state only when a call succeeds (BR-SVC-1), converts U4 views to web views, and maps U4 and U3 errors to their fixed public messages.
2. **Composition root**: new `web/composition.py` builds U1 (store, search, grounding), U2 (`build_chain`, `build_checklist`), U4 (gateway, skill mapper, services) once at startup. A search adapter adds course fields to U1's hits. Startup fails with a clear message when the index is missing.
3. **Real mode is the default for the served app**: `web/main.py` provides `create_production_app()`, which the Docker command runs with `--factory`. `COURSE_PLANNER_FAKE_SERVICES=1` serves the fake app. `create_app()` keeps fake mode as its default, so existing tests are unchanged.
4. **Session end**: `SessionStore` calls removal hooks on expiry, eviction and clear; the production app registers `RevisionService.end_session` (U4 swap-in step 5, FR-1.7).
5. **No U1 to U4 source changes.**

## Steps

- [x] Step 1: `SessionStore` removal hooks and `SessionState.agent_state`
- [x] Step 2: `web/real_services.py` adapters (profile, career, planning, revision, export, health)
- [x] Step 3: `web/composition.py` (search adapter, embedder adapter, service construction, startup checks)
- [x] Step 4: `web/main.py` production factory; Dockerfile command and reviewed-skills data
- [x] Step 5: Template wording that said "fixture" for real data
- [x] Step 6: Tests: adapters against real U1 to U4 on the fixture snapshot, with the model runtime unavailable for LLM steps and scripted U4 results for planning views
- [x] Step 7: Local checks (ruff, format, mypy, full pytest) and the build-and-test summary update

## Results (2026-12-17)

- Full suite 555 passed, 3 deselected (llm marker); ruff, format, mypy clean (74 files).
- Found and fixed during integration:
  - **U1 bug** (`catalog/search.py`): the Chroma `where` filter put `$gte` and `$lte` in one expression, which Chroma rejects, so every real vector search failed. Now uses `$and`; regression test `test_hybrid_search_level_filter_runs_on_real_chroma`. Owner Addis to review.
  - **U4 and U1 code normalization differ**: U4's `normalize_code` rejects `cs1110` and `CS-1110`, which U1 accepts. The adapter normalizes with U1 before calling U4. Owner Revanth to decide whether U4 should reuse U1's normalizer.
- Not changed, noted for owners: U4 explanations end with "Prerequisites: Met." and the plan template prints the verdict again (U5, Erick).
- Docker image not rebuilt after the change (`docker compose build` to verify).
