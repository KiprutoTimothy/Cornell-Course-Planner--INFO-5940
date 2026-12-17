# U5 Web and Evaluation Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation
**Unit**: U5 Web and Evaluation
**Owner**: Member 5 (Erick)
**Status**: Complete except step 27, which is partly done. Real U4 integration was finished on 2026-12-16 ([u4-u5-integration-plan.md](u4-u5-integration-plan.md)). The live evaluation and DR-1 to DR-8 were run in Build and Test. The dependency-audit disposition and the human accessibility review are open as known deviations D-4 and D-5 ([build-and-test-summary.md](../build-and-test/build-and-test-summary.md)).
**Prerequisites**:
- U5 Functional Design approved
- U1 fixture catalog and catalog components available
- U2 and U3 domain models available
- U4 interfaces documented in `services.md`
- Shared NFR Requirements and NFR Design approved

## Unit Context

U5 owns C28 through C34 and the ExportService portion of C27. It owns the student-facing web application and the evaluation evidence used by the team.

Primary stories:
- US-1.1, US-1.2
- US-8.1
- US-9.1
- US-10.2, US-10.3
- US-11.1 through US-11.4

Contributing story implementation:
- US-1.4
- US-4.1
- US-5.1 through US-5.3
- US-6.1 through US-6.3
- US-7.1 through US-7.4
- US-10.4

The implementation will use fake U4 service implementations for Wave 1. It will replace them with real U4 services in Wave 2 without changing route contracts.

## Execution Order

- [x] 1. Add approved runtime dependencies: FastAPI, Uvicorn, Jinja2, and HTMX vendor assets.
  - Target: `pyproject.toml`, `uv.lock`, `src/course_planner/web/static/vendor/`
- [x] 2. Create the FastAPI app factory and application startup hooks.
  - Target: `src/course_planner/web/app.py`
  - App factory, injected provider support, and a real-service startup guard exist; U4 catalog/index/model warm-up remains pending.
- [x] 3. Implement C28 `SessionState`, `SessionStore`, cookies, idle timeout, session eviction, and per-session locks.
  - Target: `src/course_planner/web/session.py`
  - Limit: 21 active sessions.
- [x] 4. Implement C29 security middleware and CSRF utilities.
  - Target: `src/course_planner/web/security.py`
  - Include security headers, 64 KB body limit, CSRF, request IDs, and 10-chat/minute limits.
- [x] 5. Implement C32 global error handling and generic fragments.
  - Target: `src/course_planner/web/errors.py`
  - Preserve session state and expose no stack traces.
- [x] 6. Implement C31 shallow and deep health routes.
  - Target: `src/course_planner/web/health.py`
  - Shallow health responds; deep health truthfully reports not configured until U4 health is wired.
- [x] 7. Create U5 Pydantic form and view models for routes.
  - Target: `src/course_planner/web/models.py`
  - Use `extra="forbid"` and field-length/format validation.
- [x] 8. Create fake U4 service implementations that satisfy the C27 signatures.
  - Target: `src/course_planner/web/fakes.py`
  - Fixture-backed fakes implement the route-facing protocols without claiming real planning behavior.
  - Do not duplicate U2 or U3 business rules.
- [x] 9. Create FastAPI dependency functions that choose fake or real U4 services.
  - Target: `src/course_planner/web/dependencies.py`
  - Fakes are the default; `create_app` supports overrides and refuses real mode unless all service providers are injected.
- [x] 10. Implement profile and course routes and templates.
  - Trace: US-1.1, US-1.2
  - Target: `src/course_planner/web/routes/profile.py`, `templates/profile.html`, and partials.
- [x] 11. Implement constraints, fixed courses, unavailable terms, interests, and avoided topics.
  - Trace: US-1.3
  - Target: profile routes, templates, and Pydantic forms.
- [x] 12. Implement prerequisite checklist routes and confirmed-prerequisite review.
  - Trace: US-1.4
  - Target: `src/course_planner/web/routes/checklist.py` and checklist partials.
  - Routes use fakes and support checklist confirmation, session persistence, and confirmed-list review; U4 rechecking remains pending.
- [x] 13. Implement career goal, guided follow-up, skill editing, and career comparison pages.
  - Trace: US-2.1 through US-2.4
  - Goal entry, follow-up, skill editing, comparison, and selection are fake-backed and labeled.
- [x] 14. Implement recommendation and plan display fragments.
  - Trace: US-3.1, US-4.1, US-5.1 through US-5.3, US-6.1 through US-6.3
  - Plan/conflict fragments validate output shape and official roster links; real recommendations, verdicts, and offerings remain pending.
- [x] 15. Implement chat and revision HTMX fragments.
  - Trace: US-7.1 through US-7.4
  - Chat, safe conflict resolution, and explicit fake revision response are implemented; grounded answers and real plan edits require U4.
- [x] 16. Implement U5 route and template unit/integration tests.
  - Target: `tests/unit/web/`, `tests/integration/`
  - Route, validation, cookie, CSRF, body-size, rate-limit, session-lock/cap, and privacy-oriented behavior are covered.
- [x] 17. Implement accessibility checks for custom elements and keyboard flows.
  - Target: `tests/integration/test_web_accessibility.py`
  - Native controls, labels, live regions, focus styling, and structural checks are present; human screen-reader review remains manual.
- [x] 18. Implement C33 evaluation case models and fixture loading.
  - Target: `src/course_planner/evaluation/cases.py`
  - Load 10 profiles and 40 prerequisite cases.
  - Erick reviewed each expected verdict against its original prerequisite text; reviewer attribution is recorded. Outcome evaluation awaits U4 integration.
- [ ] 19. Complete C34 outcome evaluation using in-process U4/U1/U2/U3 services. **Blocked: U4 is pending**
  - Target: `src/course_planner/evaluation/runner.py`, `scripts/run_evaluation.py`
  - Current command validates and counts fixtures, but does not execute the real-service outcome metrics.
- [x] 20. Add evaluation report rendering and dated report output.
  - Target: `evaluation/reports/`, `src/course_planner/evaluation/report.py`
  - Dated reports record the configured model and reviewer state; unavailable outcome metrics display as not measured.
- [x] 21. Add evaluation unit and integration tests.
  - Target: `tests/unit/evaluation/`, `tests/integration/test_evaluation.py`
  - Fixture and blocked-report tests pass; real-service outcome tests remain blocked on U4.
- [x] 22. Implement the ExportService route and Markdown stream as the final feature.
  - Trace: US-8.1
  - Target: `src/course_planner/web/routes/export.py`, `src/course_planner/evaluation/` only if shared
  - Stream only; do not write exported student data to disk.
- [x] 23. Replace fake U4 services with real U4 service dependencies. Done 2026-12-16: `web/real_services.py`, `web/composition.py`, `web/main.py`; `tests/integration/test_real_services.py` (see u4-u5-integration-plan.md).
  - Keep the route signatures and view models unchanged.
  - Run real profile, plan, revision, health, checklist, and export flows.
- [x] 24. Add Dockerfile and Docker Compose setup.
  - Target: `Dockerfile`, `docker-compose.yml`, `.env.example`
  - Bind only `127.0.0.1:8000`, run one Uvicorn worker, and reach host Ollama with host gateway settings.
  - Local image build, Compose configuration validation, and a container `/health` smoke test passed.
- [x] 25. Add U5 implementation summary and user setup documentation.
  - Target: `aidlc-docs/construction/u5-web-and-evaluation/code/code-summary.md`, `README.md`
- [x] 26. Run U5 and full CI-profile tests, lint, formatting, type checks, and coverage gates.
  - Commands:
    - `HYPOTHESIS_PROFILE=ci uv run pytest -m "not llm" --cov=course_planner --cov-report=term --cov-fail-under=70`
    - `uv run ruff check .`
    - `uv run ruff format --check src/course_planner/web src/course_planner/evaluation tests`
    - `uv run mypy src`
  - Verified: 336 tests passed; total coverage 95.42% (catalog 91%, prerequisite 99%, planner 98%); lint, formatting, type checks, Compose validation, Docker image build, and the fixture-status evaluation command passed.
  - The CI-pinned `pip-audit==2.9.0` reports eight unresolved advisories: four in ChromaDB 1.5.9 and four in orjson 3.13.0; no fix versions were reported.
- [ ] 27. Complete Build and Test journeys and resiliency checks. **Partly done; the rest is open as known deviations in build-and-test-summary.md**
  - Run the two MVP journeys. (Open: no recorded pass in the Build and Test documents)
  - Run DR-1 through DR-8 on the supported laptop(s). (Done 2026-12-17: DR-1 to DR-4, DR-7 and DR-8 are automated in `tests/integration/test_resiliency_drills.py`; DR-5 and DR-6 were run by hand and passed.)
  - Run the real-service evaluation and record all outcome metrics. (Done 2026-12-16: `run_evaluation.py --live`; NFR-2.1 to 2.3 pass; first-plan time fails (D-1); explanation coverage needs a live rerun (D-2); relevance is not measured (D-3).)
  - Resolve or formally disposition the eight findings so the configured CI dependency-audit job passes. (Open: D-4, disposition proposed in security-test-instructions.md)
- [x] 28. Export implemented and retained; drop remains a documented fallback only.

## Test Completion Criteria

- Every U5 route has integration coverage.
- Security headers are asserted on HTML responses.
- CSRF, body limit, chat rate limit, session eviction, busy-session lock, and privacy behavior pass.
- Automated accessibility structure checks pass; human keyboard and screen-reader review remains pending.
- The profile, checklist, plan, chat, and health flows pass against fakes.
- The profile, plan, checklist, and chat flows pass against real U4 services.
- Both MVP journeys pass against real U4 services.
- The evaluation runner outputs a dated report with all five metrics.
- No fabricated course reaches a UI route.
- Markdown export is streamed and not persisted.

## Generation Boundaries

- U5 does not modify U1, U2, or U3 business logic.
- U5 may not call LangChain, LangGraph, or the LLM client directly.
- U5 consumes U4 service interfaces only.
- U5 calls U3's validator and fixer through U4 services; it never bypasses them.
- U5 owns only `src/course_planner/web/`, `src/course_planner/evaluation/`, U5 tests, and U5 scripts.
- U5 may update shared `pyproject.toml`, lock files, Docker files, and README through the normal team approval workflow.

## Remaining External Work

- U4 owner: provide and integrate the real profile, career, planning, revision, health, checklist, and export service implementations.
- Team/dependency owners: resolve or formally disposition the eight ChromaDB/orjson advisories before the dependency-audit CI job can pass.
- Team: run the applicable DR-1 through DR-8 laptop drills and human accessibility review.

## Story Traceability

| Story | Implementation steps |
|---|---|
| US-1.1, US-1.2, US-1.4 | 7, 10, 11, 12 |
| US-2.1 through US-2.4 | 13 |
| US-3.1, US-4.1, US-5.1 through US-5.3 | 14 |
| US-6.1 through US-6.3 | 14 |
| US-7.1 through US-7.4 | 15 |
| US-8.1 | 22 |
| US-9.1 | 14 |
| US-10.2, US-10.3 | 18 through 21 |
| US-10.4 | 2, 6, 24, 25 |
| US-11.1 | 16, 17 |
| US-11.2 | 3, 4, 5 |
| US-11.3 | 5, 6 |
| US-11.4 | 4, 7, 16 |

## Immediate Blockers

- U4's real services are not implemented in this checkout. Fake-backed UI work is complete, but real integration and outcome evaluation remain blocked.
- Revanth's service signatures and view models must remain frozen after the contracts step.
- U1 fixture data is already available.
- U2 and U3 code and tests are already present.
- Ten profiles and 40 prerequisite cases are present; all 40 have reviewer attribution. Their expected verdicts have not been evaluated against real U2/U4 services.
