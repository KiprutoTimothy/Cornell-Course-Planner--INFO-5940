# U5 Web and Evaluation Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U5 Web and Evaluation
**Owner**: Member 5 (Erick)
**Status**: Planning

**Scope sources**:
- `aidlc-docs/inception/application-design/unit-of-work.md`
- `aidlc-docs/inception/application-design/unit-of-work-story-map.md`
- `aidlc-docs/inception/application-design/unit-of-work-dependency.md`
- `aidlc-docs/inception/application-design/components.md`
- `aidlc-docs/inception/application-design/component-methods.md`
- `aidlc-docs/inception/application-design/services.md`
- `aidlc-docs/inception/requirements/requirements.md`
- `aidlc-docs/inception/user-stories/stories.md`
- `docs/technical-environment.md`
- `aidlc-docs/construction/shared/nfr-requirements/nfr-requirements.md`
- `aidlc-docs/construction/shared/nfr-design/nfr-design-patterns.md`
- `aidlc-docs/construction/shared/nfr-design/logical-components.md`

## 1. Unit Context

U5 owns C28 through C34 and the ExportService portion of C27:

- C28 Session Store
- C29 Security Middleware
- C30 Routes and Templates
- C31 Health Checks
- C32 Error Handler
- C33 Evaluation Cases
- C34 Evaluation Runner
- ExportService

U5's primary stories are US-1.1, US-1.2, US-8.1, US-9.1, US-10.2, US-10.3, and US-11.1 through US-11.4.

U5 also implements the web portions of US-1.4, US-4.1, US-5.1 through US-5.3, US-6.1 through US-6.3, US-7.1 through US-7.4, and US-10.4.

## 2. Delivery Strategy

Use two delivery waves:

1. **Wave 1, independent UI shell**
   - Build FastAPI routes and Jinja2/HTMX templates against fake implementations of U4 service signatures.
   - Use U1 fixture catalog data for course labels and examples.
   - Complete profile, course, checklist, plan, chat, health, error, and evaluation-review screens.
   - Complete security middleware, session state, accessibility behavior, and route tests.

2. **Wave 2, real integration**
   - Replace fake services with Revanth's U4 implementation.
   - Run the real MVP journeys in process and through HTTP.
   - Finish evaluation profiles, prerequisite cases, report metrics, Docker setup, and resiliency drills.

Markdown export is the explicit last feature. It is removed from scope if the deadline prevents it, because US-8.1 is Should Have.

## 3. Functional Design Work

- [x] 1. Define U5 domain entities and relationships:
  - `SessionState`
  - `SessionCache`
  - profile and course form models
  - checklist view models
  - plan and chat view models
  - evaluation profile and prerequisite case models
  - evaluation report models
- [x] 2. Define route and template ownership:
  - full-page routes
  - HTMX fragment routes
  - health routes
  - error fragment
  - streamed Markdown download
  - stable `data-testid` values for automation
- [x] 3. Define final form fields and Pydantic validation:
  - profile fields and credit limits
  - completed and in-progress course lists
  - constraints and unavailable terms
  - career goal and skill edits
  - checklist confirmations
  - chat message and message length
  - profile/plan revision forms
- [x] 4. Define Session Store behavior:
  - random ID and cookie settings
  - 60-minute idle timeout
  - 21-session cap
  - oldest-idle eviction
  - per-session lock
  - in-memory skill and avoided-topic caches
  - clear-on-session-end behavior
- [x] 5. Define the security middleware chain:
  - security headers
  - 64 KB body limit
  - CSRF validation
  - chat rate limit of 10 requests/minute/session
  - request ID
  - local-host/CORS constraints
- [x] 6. Define the error behavior:
  - generic 4xx and 5xx fragment
  - no stack traces or student data in logs
  - state preserved after typed LLM failures
  - breaker-open and warm-up states
- [x] 7. Define the health behavior:
  - `GET /health`
  - `GET /health/deep`
  - warming-up state
  - model-circuit-open state
  - startup embedding-model mismatch failure
- [x] 8. Define profile and checklist UI flows:
  - courses offered
  - checklist course codes and clauses
  - confirmed code and clause review/removal
  - incremental recheck feedback
  - "not in loaded catalog" note
- [x] 9. Define plan and chat UI flows:
  - plan by term
  - verdict, offering, and advisory states
  - source links
  - chat answers and plan change feedback
  - busy-session response
  - conflict choice UI
- [x] 10. Define evaluation harness inputs and report:
  - 10 evaluation profiles
  - 40 labeled prerequisite cases
  - reviewer name and reviewed state
  - fabricated-course count
  - verdict agreement
  - plan validity
  - explanation coverage
  - first-plan median time
  - dated report output
- [x] 11. Define export behavior and exact Markdown fields.
- [x] 12. Define unit-specific NFR rules:
  - WCAG 2.1 AA behavior
  - text-only status/warning labels
  - keyboard and focus behavior
  - data-testid conventions
  - route test expectations
  - evaluation timing columns
- [x] 13. Generate U5 functional design artifacts:
  - `business-logic-model.md`
  - `business-rules.md`
  - `domain-entities.md`
  - `frontend-components.md`
- [x] 14. Review the design with U1/U3/U4 interface owners and record one stage gate.

## 4. Dependencies and Fakes

Before U4 exists, U5 depends on fake implementations of the C27 signatures:

- `ProfileService`
- `CareerService`
- `PlanningService`
- `RevisionService`
- `ExportService`
- `HealthService`

The fake services return Pydantic-backed view models and fixture data. They do not duplicate U2 or U3 business logic.

U5 consumes:

- U3 `StudentProfile`, `Plan`, `PlanChange`, and `ProfileChange`
- U2 verdict and checklist models through U4 services
- U1 settings and catalog data
- U4 service signatures and view models

## 5. Recommended Start Order

1. Add FastAPI, Jinja2, Uvicorn, and HTMX vendor setup.
2. Build the app factory, session store, security middleware, and error handler.
3. Build fake U4 service implementations and Pydantic view models.
4. Build profile, course, career, and checklist routes with templates.
5. Build plan and chat fragments.
6. Build health and export routes.
7. Add route, accessibility, security, privacy, and fake-service integration tests.
8. Add evaluation case models and the evaluation runner shell.
9. Replace fakes with real U4 services.
10. Run journey tests and the resilience drills.
11. Build Docker/Compose setup and README instructions.
12. Add export last and drop it before other work if time is short.

## 6. Code and Test Layout

```text
src/course_planner/web/
src/course_planner/evaluation/
src/course_planner/resilience/
tests/unit/web/
tests/unit/evaluation/
tests/integration/
tests/fixtures/snapshot/
evaluation/
scripts/run_evaluation.py
Dockerfile
docker-compose.yml
.env.example
```

U5 owns route and template tests. U4 owns model and graph tests. U5 runs the integrated journey tests.

## 7. Definition of Done

- Every U5 route has integration coverage.
- Security headers, 64 KB body limit, CSRF, rate limiting, and session isolation are tested.
- The profile, checklist, plan, chat, and health flows work with fake services.
- The app switches to real U4 services with no route contract changes.
- Both MVP journeys run end to end.
- WCAG 2.1 AA checks cover custom elements and keyboard flows.
- Evaluation runs from one command and writes a dated report with all five metrics.
- Export works only if time remains; dropping it does not block the MVP.
- Docker Compose starts locally, exposes only `127.0.0.1:8000`, and uses the host Ollama runtime.

## 8. Extension Compliance

- **Security**: session isolation, safe rendering, CSRF, input limits, headers, privacy-preserving logs, and generic errors.
- **Resiliency**: 21-session limit, per-session lock, warm-up and health states, container restart behavior, and DR-1 through DR-8 support.
- **Property-Based Testing**: stateful/session and report invariants use property tests where useful; route and UI behavior remain example-based.
