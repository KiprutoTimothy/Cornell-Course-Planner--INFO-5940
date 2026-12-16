# U5 Business Logic Model

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U5 Web and Evaluation

## Responsibilities

U5 translates service results into safe, accessible web interactions and evaluation evidence. It does not make planning decisions or call a model directly.

The same service layer used by web routes is called directly by the evaluation runner.

## Session Lifecycle

1. A request without a session cookie creates a session ID and CSRF token.
2. The ID maps to a server-side `SessionState`.
3. Every state-changing POST checks CSRF and the per-session lock.
4. Requests update `last_active_at`.
5. Sessions expire after 60 idle minutes.
6. A 22nd active session evicts the oldest idle session.
7. Container restart clears all sessions.

## Profile and Checklist Flow

1. The profile route validates form values with Pydantic.
2. `ProfileService` updates the session profile.
3. The course route normalizes codes and reports unknown codes.
4. `ProfileService.get_checklist` provides course code and clause items.
5. A checklist POST sends checked and unchecked item IDs.
6. The service adds checked course codes and stores course-scoped clauses.
7. The plan and affected verdicts are rechecked incrementally.
8. The UI shows what changed and leaves unaffected placements in place.

## Plan and Chat Flow

1. `PlanningService.create_plan` returns `PlanView` or `ConflictView`.
2. U5 only renders a plan that has passed U3 validation.
3. A chat POST passes text to `RevisionService.handle_message`.
4. U4 applies only structured proposals through U3.
5. U5 renders a changed plan, a grounded answer, or a safe conflict/error fragment.
6. The UI rejects a second plan/chat request while the same session lock is held.

## Health Flow

1. `/health` reports shallow app availability.
2. `/health/deep` reports Ollama, SQLite, Chroma, and embedding-model state.
3. Startup refuses to run on an embedding-model mismatch.
4. Warm-up and breaker-open states are visible in text.

## Evaluation Flow

1. Load evaluation profiles and prerequisite cases.
2. Call the same service methods used by web routes.
3. Run fabricated-course, verdict, validity, explanation, and timing measurements.
4. Flag cases with no reviewer.
5. Write a dated report and print a terminal summary.
6. Never change or persist student session state on disk.

## Testable Properties

| Property | Category | Invariant |
|---|---|---|
| Course-list normalization | Idempotence and invariant | Reapplying the same valid input yields the same normalized unique course list; every result uses the normalized course-code format. |
| Skill form normalization | Round-trip | Parsing and formatting a valid skill list preserves the normalized list. |
| Session store | Stateful model | After every create/reuse operation, active sessions stay within the configured cap, active CSRF tokens are unique, retained IDs reuse the same state, and evicted IDs cannot recover the evicted state. |

These properties are implemented in `tests/property/web/test_web_properties.py` using Hypothesis domain generators and a state machine. Example-based tests remain in `tests/unit/web/` and `tests/integration/`.
