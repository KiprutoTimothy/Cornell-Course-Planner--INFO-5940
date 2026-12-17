# Build and Test Summary

## Local build and automated tests

- **Python build**: Passed through the complete test, lint, formatting, and type-check commands.
- **Docker image**: `docker build -t cornell-course-planner-u5-check .` passed on 2026-12-16.
- **Compose and runtime**: `docker compose config --quiet` passed; a temporary container returned `{"status":"ok"}` from `/health`.
- **Full CI-profile test selection**: 336 passed, 0 failed.
- **Coverage**: 95.42% overall; catalog 91%, prerequisites 99%, planner 98%.
- **Ruff lint**: Passed.
- **Scoped Ruff formatting check**: Passed (74 files).
- **Mypy**: Passed for 47 source files.
- **Evaluation command**: Passed as a fixture/status report; 10 profiles and 40 prerequisite cases, all 40 marked reviewed. No outcome metric was measured.
- **GitHub Actions**: Workflow configuration was validated locally, but the workflow has not been run on GitHub.

## Security and resiliency status

- Web security tests and request-log privacy checks pass.
- The CI-pinned dependency audit is **blocked** by eight reported findings in ChromaDB 1.5.9 and orjson 3.13.0; the scanner reported no fix versions.
- Hypothesis properties, including stateful session-store invariants, pass under the deterministic CI profile.
- The full DR-1 through DR-8 laptop drill set and human keyboard/screen-reader review are not complete.

## Integration and evaluation status

**Update 2026-12-17 (U4 to U5 integration):** the web app now runs on the real U1 to U4 services by default (`web/main.py`; Docker uses it). `tests/integration/test_real_services.py` (10 tests) drives the web routes through real search, grounding, prerequisites, planner and U4 services with a scripted model. Integration found and fixed a U1 bug: the Chroma level filter used two operators in one expression, so every real vector search raised an error (`catalog/search.py`, regression test added). Full suite: 555 passed, 3 deselected; ruff, format and mypy clean (74 files). The Docker image was not rebuilt after this change.

Still not measured against a live model and the full roster index:

- Real profile, career, checklist, planning, revision, health, and export integration is pending.
- The two real MVP journeys have not been run.
- Fabrication, prerequisite agreement, plan validity, explanation coverage, recommendation relevance, and first-plan time remain **Not measured** against real services.

## Overall outcome

- **U5 fake-backed implementation**: Complete.
- **U5 automated local verification**: Passed.
- **Project-wide Build and Test stage**: Incomplete; live-model MVP journeys and metrics, dependency-audit disposition, manual resiliency checks, and human accessibility review remain.
- **Ready for Operations**: No.

## Required follow-up

1. Done 2026-12-17: real services wired into the web app (see the update above).
2. Dependency owners/team: resolve or formally disposition the eight audit findings so CI can pass.
3. Team: run both MVP journeys and the real-service evaluation; record the five outcome metrics.
4. Erick with the team: run DR-1 through DR-8 on supported laptop(s) after U4 integration and record results.
5. Team: complete human keyboard and screen-reader review.
6. Review this summary before deciding whether project-wide Build and Test can proceed to Operations.
