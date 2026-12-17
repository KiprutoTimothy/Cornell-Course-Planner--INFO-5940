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

## Update 2026-12-17 (real data, live run, drills)

**Real catalog**: `ingest_roster.py` (32 rosters: 4 terms, 8 subjects) gives 928 courses; new `scripts/parse_rules.py` stores 561 rules (277 pattern-verified, 284 unverified, shown as "Needs review"). The optional two-pass LLM parse was not run in full: with thinking on, `qwen3:8b` exceeds the 60 s call timeout on this laptop, and without it a full pass would take hours.

**Defects found on real data and fixed** (owners to review): U1 terms endpoint (`/config/rosters.json`), U1 response shapes (`data.classes`), U1 mapping of real class records and merge of a course across terms, U1 fastembed output passed to Chroma (`catalog/embedding.py`), U1 FTS5 query syntax (`fts_query`), U1 Chroma level filter; U4 `RuleDraft` untagged leaves; adapter normalizes course codes for U4.

**Live evaluation** (`run_evaluation.py --live`, `qwen3:8b`, report `evaluation/reports/evaluation-2026-12-17-live.md`):

| Metric | Result | Target |
|---|---|---|
| Prerequisite agreement (40 cases) | 100% | ≥ 90%: pass |
| Fabricated courses shown | 0 (2 caught by grounding) | 0: pass |
| Profiles with a plan | 0 of 10 (all constraint conflicts) | fail, cause not yet diagnosed |
| Plan validity, explanation coverage | not measured (no plans) | 100% |
| Time to result | 100 to 154 s, median about 117 s | < 90 s: fail |
| Recommendation relevance | not measured (2 human reviewers) | ≥ 80% |

**Drills**: DR-1 to DR-4, DR-7, DR-8 automated in `tests/integration/test_resiliency_drills.py`: pass. DR-5: delete `data/index`, `uv run python scripts/build_index.py`: 15 s (cold, with model download: 1 min 43 s), target < 10 min: pass. DR-6: Docker Desktop 29.10.2; image built in 122 s; `docker compose restart`: healthy again in 9 s, old session gone (by design), deep health ok for model, SQLite and Chroma: pass (warm-up call itself not visible in the logs).

**Full suite**: 564 passed, 3 deselected (llm marker); ruff, format and mypy (76 files) clean.

**Still open**: diagnose and fix the 0/10 planning conflicts; first-plan time over 90 s; team approval of the audit disposition (security-test-instructions.md); human keyboard and screen-reader review; relevance review by 2 reviewers; GitHub Actions run on GitHub. Ready for Operations: No.

### Live rerun after the planning fixes (2026-12-17)

U3 Fixer (BR-FIX-9) and U4 picker (BR-PLN-4, revised) changed; see the business rules. Report: `evaluation/reports/evaluation-2026-12-17-live.md` (overwrote the first live run's report).

| Metric | Before | After | Target |
|---|---|---|---|
| Profiles with a plan | 0 of 10 | 5 of 10 (P1, P3, P4, P5, P7) | 10 of 10 |
| Plan validity (of plans produced) | n/a | 100% | 100% (NFR-2.3) |
| Explanation coverage | n/a | 96.8% | 100% (NFR-2.4) |
| Fabricated courses shown | 0 | 0 (5 caught by grounding) | 0 (NFR-2.1) |
| Prerequisite agreement | 100% | 100% | at least 90% (NFR-2.2) |
| Median first-plan time | about 117 s (all conflicts) | 159 s | under 90 s (NFR-1.1) |

Still open: conflicts for P2, P6, P9 (masters, 12 to 15 credits) and P8, P10 (undergraduate); the report does not record conflict reasons, so these need a per-profile rerun. Explanation coverage misses 3 courses. First-plan time is worse because more courses are explained. Full suite: 566 passed.

### Second live rerun after U4 re-pick and taken-overlap fixes (2026-12-17)

U4 BR-PLN-11 added (re-pick when courses cannot be placed; taken courses block overlapping bundles). Report: `evaluation/reports/evaluation-2026-12-17-live.md`.

| Metric | First run | After Fixer and picker fixes | After re-pick fix | Target |
|---|---|---|---|---|
| Profiles with a plan | 0 of 10 | 5 of 10 | **10 of 10** | 10 of 10 |
| Plan validity | n/a | 100% | 100% | 100% (NFR-2.3) |
| Explanation coverage | n/a | 96.8% | 93.7% | 100% (NFR-2.4) |
| Fabricated courses shown | 0 | 0 (5 caught) | 0 (8 caught) | 0 (NFR-2.1) |
| Prerequisite agreement | 100% | 100% | 100% | at least 90% (NFR-2.2) |
| Median first-plan time | about 117 s | 159 s | 151 s | under 90 s (NFR-1.1) |

Still open: explanation coverage (the model skips some courses in its one explanation call; 12 of 189 courses unexplained across 6 profiles) and first-plan time. Full suite: 569 passed.
