# U5 Web and Evaluation - Current Implementation Status

**Stage**: CONSTRUCTION - Code Generation
**Unit**: U5 Web and Evaluation
**Owner**: Member 5 (Erick)
**Status**: Complete. The sections below record U5 as it stood at its own Code Generation, when the app ran only on fakes. **Update 2026-12-17:** the served app now runs on the real U1 to U4 services by default (`web/main.py`, `web/real_services.py`, `web/composition.py`), and `COURSE_PLANNER_FAKE_SERVICES=1` serves the fake app. The live evaluation and DR-1 to DR-8 have been run. Still open: the dependency-audit disposition (D-4) and the human keyboard and screen-reader review (D-5). See [build-and-test-summary.md](../../build-and-test/build-and-test-summary.md).

## Created

- Fake-default FastAPI app factory, injectable service dependencies, and a startup guard for real-service mode.
- Session-local profile, course, constraint, career, checklist, chat, plan, and export journeys with CSRF, session locking, idle expiry, and 21-session cap.
- Bounded Pydantic input/view models, safe validation errors, structured request/error logs that omit user content, CSP/security headers, 64 KB body cap, and 10-chat/minute rate limit.
- Accessible server-rendered Jinja templates with native keyboard-operable controls, explicit labels, focus styling, live regions, and a fake-service notice.
- Fake service journeys for career follow-up, editing, career comparison, checklist confirmation, conflict handling, health status, chat, and streaming Markdown export. Fixtures are clearly labeled and are not represented as real recommendations.
- Vendored HTMX 2.0.4, local-only Docker Compose binding, pinned CI actions, locked dependency scanning, and Dependabot configuration.
- Ten evaluation profiles and 40 prerequisite cases; Erick reviewed the expected verdicts and the reviewer is recorded.
- Hypothesis properties for normalization and session-state invariants; route, security, and structural accessibility integration tests.
- Evaluation report retains accurate “Not measured” outcomes until real U4 services are available.

## Incomplete

Status as of 2026-12-17 is in brackets.

- Integrate U4's real services and complete model/catalog startup health checks. [Done: real services are the default; deep health checks the model, SQLite and Chroma.]
- Run both MVP journeys and the five outcome metrics against the real services. [Live evaluation run: NFR-2.1 to 2.3 pass; first-plan time fails (D-1); coverage needs a live rerun (D-2); relevance not measured (D-3).]
- Resolve eight reported upstream advisories (four ChromaDB, four orjson; no fix versions reported) before the CI dependency audit can pass. [Open: D-4; disposition proposed, awaiting team approval.]
- Run DR-1 through DR-8 where applicable on the team's supported laptops. [Done: all pass.]
- Perform human keyboard and screen-reader review; automated tests verify labels, native controls, live regions, and focus styling only. [Open: D-5.]
