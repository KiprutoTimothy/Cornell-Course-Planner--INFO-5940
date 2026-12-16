# Shared NFR Design Patterns (system-wide)

**Stage**: CONSTRUCTION - NFR Design
**Scope**: All units, run once (Units Generation Q7:A)
**Owner**: Revanth; QA review Erick; team approval at one gate
**Decisions used**: `construction/plans/shared-nfr-design-plan.md` Q1 to Q8 and F1 to F3
**Implements**: `construction/shared/nfr-requirements/nfr-requirements.md` (IDs NFR-S-*) and `requirements.md` NFR-1 to NFR-8
**Components**: see `logical-components.md` (LC-1 to LC-9)

---

## 1. Resilience Patterns

### RP-1 Timeout and fixed retry (carried over)
- Every LLM call: 60 s timeout, 3 attempts with tenacity and backoff; every Roster request: 10 s timeout (NFR-1.2, NFR-3.1, NFR-S-REL-1).
- After the last attempt: a generic error that keeps the student's inputs and current plan.
- **Where**: LC-2 retry wrapper (shared), used by U4's LLM Gateway and U1's Roster Client.

### RP-2 Circuit breaker for the model runtime (Q2:A)
- **States**: closed → open after **3 consecutive failed LLM calls** (each after its own retries) → half-open after **30 s**: the next call is a trial; success closes, failure re-opens.
- **While open**: new LLM requests fail at once with "The model runtime is not reachable" plus the fix-it hint from the health page (NFR-3.2). No 60-second waits.
- **Still working while open**: viewing the plan, form edits (Plan Editor, Validator, Fixer), prerequisite checklists, export. These never call the model (NFR-7.1).
- **Scope**: one breaker per model endpoint, shared by all sessions.
- **Where**: LC-1 (shared primitive), wrapped by U4's LLM Gateway. The deep health check reads its state.
- **Satisfies**: NFR-3.2, NFR-S-REL-1, RESILIENCY-10.

### RP-3 Propose, validate, retry, fix (carried over, F2:A)
- The first proposal plus **up to 2 retries** (3 proposals in total), then the deterministic Fixer, whatever the elapsed time (Q3:B). No overall deadline tracker.
- Only a validated plan or a conflict is returned (FR-6.7, U3 BR-FIX-4).
- **Where**: U4 Planning Graph, U3 Validator and Fixer. `PLACEMENT_RETRIES=2`.

### RP-4 Fail-safe degradation
| Failure | Behavior | Source |
|---|---|---|
| Similarity call fails (U1) | Rank without avoided topics; list marked "topics to avoid not applied" | U3 BR-ERR-4 |
| LLM output fails schema validation | Counts as a failed attempt (RP-1); never shown | technical-environment.md |
| Fabricated course code | Removed and logged as a fabrication event | FR-4.5 |
| Unhandled exception | Global handler: safe page, no stack trace, logged with request ID | NFR-3.3 |
| Embedding model mismatch at startup | App refuses to start, with a message | C31 |

### RP-5 Health checks (carried over, extended)
- `/health` (shallow) and `/health/deep` (Ollama, SQLite, Chroma, embedding match), plus two new states: **"warming up"** (RP-8 not finished) and **"model circuit open"** (RP-2).

---

## 2. Resiliency Testing (RESILIENCY-14, Q1 and F1:A)

No existing practice exists, so AI-DLC proposes these failure drills. They run **once in Build and Test** on one laptop. Results go in the evaluation report and `audit.md`. Each drill also has an automated version where possible (with fakes, no Ollama).

| ID | Drill | How | Pass criteria | Automated test |
|---|---|---|---|---|
| DR-1 | Model runtime stops mid-session | Stop Ollama during a chat edit | The breaker opens after 3 failed calls; the student sees "not reachable"; plan view and form edits still work; inputs and plan kept | Fake model raising errors |
| DR-2 | Model runtime returns | Restart Ollama | After 30 s the half-open trial succeeds and chat works without an app restart | Fake model recovering; fake clock |
| DR-3 | Slow model | Fake model sleeping past the timeout | Each call times out at 60 s; after retries, a generic error; nothing hangs | Yes |
| DR-4 | Malformed LLM output | Fake model returning invalid JSON and non-catalog codes | Counted as failed attempts; fabricated codes removed and logged; Fixer or conflict reached | Yes |
| DR-5 | Index lost | Delete `data/index/`, run the documented rebuild command | Back to working in under 10 minutes (NFR-S-AV-3) | Manual |
| DR-6 | Container restart | `docker compose restart` | App healthy again; sessions cleared (by design); warm-up runs | Manual |
| DR-7 | Session cap | Start 22 sessions | The session idle longest is removed; no data written to disk | Yes |
| DR-8 | Busy session | Send a second chat while one is running | "Still working on your last request" | Yes |

---

## 3. Performance Patterns

### PP-1 Two-level caching (Q4:A)
| Cache | Lifetime | Contents | Rule |
|---|---|---|---|
| App cache | App lifetime | Course records, stored rules, offering history, forbidden overlaps, course embeddings (read-only catalog data) | LRU in memory; the catalog never changes while the app runs |
| Session cache | Session lifetime | Skill map for the current career goal; embeddings of the student's avoided topics | Cleared when the session ends, expires, or is evicted. Never shared across sessions |

- A changed career goal or `avoid_topics` replaces the matching session-cache entry.
- **Where**: LC-4 (shared primitive); U1 uses it for the app cache inside `CatalogStore`; U5's Session Store owns the session cache.
- **Satisfies**: NFR-1.1, NFR-S-PERF-3, FR-1.7.

### PP-2 Model warm-up (Q5:A)
- At startup: load FastEmbed and open Chroma; send one minimal Ollama request (a one-token prompt, `max_tokens=1`) so the model is in memory before the first plan.
- Every LLM request sets Ollama `keep_alive` to 30 minutes.
- `/health/deep` reports "warming up" until the warm-up finishes; a failed warm-up counts toward the breaker (RP-2).
- **Where**: LC-6, run by U5 at app startup through U4's gateway.

### PP-3 Deterministic code budgets
- The limits NFR-S-PERF-2 to NFR-S-PERF-4 are checked by pytest timing tests on the fixture catalog (TSD-2).

---

## 4. Scalability Patterns (Q6:A)

### SP-1 One process
One Uvicorn worker (async), because sessions are in memory. Documented in the Dockerfile command.

### SP-2 One in-flight request per session
A per-session lock. A second plan or chat request while one runs returns "Still working on your last request" at once (no queueing).

### SP-3 Global LLM concurrency limit
At most **2** LLM calls at once across all sessions (a semaphore), because one laptop runs the model. A call waits for a slot; the wait counts against the call's 60-second timeout.

### SP-4 Session cap
21 active sessions, with the session idle the longest evicted first (NFR-S-CAP-1).

New settings: `LLM_MAX_CONCURRENCY=2`, `BREAKER_FAILURE_THRESHOLD=3`, `BREAKER_RESET_SECONDS=30`, `OLLAMA_KEEP_ALIVE=30m`.

---

## 5. Security Patterns

### SEC-P-1 Input validation before any LLM use (Q7:A, F3:A)
- All free text (career goal, interests, topics to avoid, chat) passes the Pydantic schema (type, maximum length, allowed formats; NFR-4.3) **before** it can reach a prompt. Invalid input is rejected with a text error and never sent to the model.
- No extra phrase screening (F3:A).

### SEC-P-2 Delimited untrusted text (Q7:A)
- Student text and catalog text (descriptions, prerequisite text) go into prompts only inside clearly marked delimiters, with a fixed instruction to treat them as data, never as instructions.
- Delimiter characters inside the text are escaped so the text cannot close the block.

### SEC-P-3 Least-privilege agent (Q7:A)
- Agent tools are read-only (search, lookups, verdicts). The agent returns only structured proposals (Pydantic models: placement, `PlanChange`, `ProfileChange`); code decides and applies them.
- Layered controls after the model: grounding check (FR-4.5), Plan Editor rules, Validator (FR-6.7).

### SEC-P-4 Reviewed prompts
- Prompts are versioned text files in `agent/prompts/` and change only through reviewed commits.

### SEC-P-5 Carried over
- Security middleware chain (headers, CSRF, body limit, rate limit 10/min), 127.0.0.1 binding, logs without student data (NFR-4). Breaker and cache logs record counts and states only.

---

## 6. Traceability

| NFR | Patterns |
|---|---|
| NFR-1.1 first plan under 90 s | PP-1, PP-2, SP-3, RP-3 |
| NFR-1.2, NFR-3.1 timeouts and retries | RP-1 |
| NFR-3.2 model unreachable | RP-2, RP-5 |
| NFR-3.3 error handler | RP-4 |
| NFR-4.3, NFR-4.8 input and prompt injection | SEC-P-1 to SEC-P-4 |
| NFR-S-CAP-1 sessions | SP-4 |
| NFR-S-PERF-1 placement retries | RP-3 |
| NFR-S-PERF-2 to 4 | PP-3 |
| NFR-S-REL-3 | RP-4 |
| NFR-S-AV-3 | DR-5 |
| RESILIENCY-14 | Section 2 |

---

## 7. Extension Compliance

| Rule | Status | Note |
|---|---|---|
| SECURITY-03 | Compliant | New logs: counts and states only |
| SECURITY-05 | Compliant | SEC-P-1 |
| SECURITY-09 | Compliant | New settings validated at startup |
| SECURITY-11 | Compliant | SEC-P-2, SEC-P-3, SEC-P-4 |
| SECURITY-15 | Compliant | RP-2, RP-4 |
| Other SECURITY rules | Carried over | Unchanged from NFR Requirements |
| RESILIENCY-06 | Compliant | RP-5 |
| RESILIENCY-10 | Compliant | RP-1, RP-2, SP-3 |
| RESILIENCY-14 | Compliant | Section 2: drills, pass criteria, results tracked in the evaluation report and `audit.md` |
| Other RESILIENCY rules | As in NFR Requirements | No change |
| PBT | N/A at this stage | The breaker state machine is a candidate for a stateful property test (PBT-06) in the `resilience` module's Code Generation |
