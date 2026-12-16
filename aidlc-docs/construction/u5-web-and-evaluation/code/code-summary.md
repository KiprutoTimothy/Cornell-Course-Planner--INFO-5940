# U5 Web and Evaluation - Current Implementation Status

**Stage**: CONSTRUCTION - Code Generation
**Unit**: U5 Web and Evaluation
**Owner**: Member 5 (Erick)
**Status**: U5-owned fake-backed implementation is complete. Real U4 integration, outcome evaluation, and specified manual laptop drills remain pending.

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

- Integrate U4's real services and complete model/catalog startup health checks. No U4 agent/service implementation is present in this checkout.
- Run both MVP journeys and the five outcome metrics against the real services; current fixture output is not a quality evaluation.
- Resolve eight reported upstream advisories (four ChromaDB, four orjson; no fix versions reported) before the CI dependency audit can pass.
- Run DR-1 through DR-8 where applicable on the team's supported laptops. Model-dependent drills require U4.
- Perform human keyboard and screen-reader review; automated tests verify labels, native controls, live regions, and focus styling only.
