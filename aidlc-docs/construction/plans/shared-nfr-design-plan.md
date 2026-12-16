# Shared NFR Design Plan (system-wide)

**Stage**: CONSTRUCTION - NFR Design
**Scope**: System-wide, run once for all units (Units Generation Q7:A)
**Owner**: Revanth; QA review Erick; team approval at one gate (NFR Requirements Q1:A, F1:A)
**Inputs**: `construction/shared/nfr-requirements/nfr-requirements.md` and `tech-stack-decisions.md`, `docs/technical-environment.md`, `application-design.md` (components C21 to C32, criticality), U3 Functional Design
**Date**: 2026-12-10

---

## Already Settled (not asked again)

| Pattern | Decision | Source |
|---|---|---|
| Timeouts and retries | 60 s per LLM call, 3 attempts with tenacity; 10 s per Roster request; 2 placement retries | NFR-1.2, NFR-3.1, NFR-S-PERF-1 |
| Validation gate | Every plan through the validator; Fixer returns plan or conflict | FR-6.7, U3 BR-FIX-4 |
| Grounding | Every LLM course code checked against the snapshot | FR-4.5 |
| Security middleware | CSP and headers, 127.0.0.1, CORS same origin, CSRF token, 64 KB body limit, 10 chat requests per minute | NFR-4 |
| Sessions | In memory, 60-minute idle timeout, cap 21 with oldest-idle eviction (C28, U5) | FR-1.7, NFR-S-CAP-1 |
| Logging | JSON logs, request ID, no student data | NFR-4.2 |
| Health | `/health` shallow, `/health/deep` (Ollama, SQLite, Chroma, embedding match) (C31) | NFR-3.2 |

---

## Part 1: Planning Checklist

- [x] Step 1: Analyze shared NFR requirements
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (all five categories evaluated: resilience, scalability, performance, security, logical components)
- [x] Step 4: Store the plan
- [x] Step 5: Collect answers, check for ambiguity, add follow-ups if needed (answers received 2026-12-10; follow-ups F1 to F3 answered; no ambiguity left)

## Part 2: Generation Checklist

- [x] Step 6a: `aidlc-docs/construction/shared/nfr-design/nfr-design-patterns.md`: resilience, performance, scalability, and security patterns, each mapped to the NFR IDs it satisfies and the unit that implements it
- [x] Step 6b: `aidlc-docs/construction/shared/nfr-design/logical-components.md`: logical components (gateway guard, caches, deadline tracker, session store, middleware chain, health checks) with owner unit, interfaces, and a Mermaid diagram with a text alternative
- [x] Step 6c: Resiliency test scenarios (RESILIENCY-14) per the answer to Question 1
- [x] Step 6d: Validate content; extension compliance summary
- [x] Step 7: Present the completion message
- [x] Step 8: Get explicit approval
- [x] Step 9: Log approval, update `aidlc-state.md`

---

## Questions

Put a letter (or text for X) after each `[Answer]:` tag. "(Recommended)" is the AI's suggestion, not a decision.

### Question 1: Resiliency Testing Approach (RESILIENCY-14)
How will resiliency mechanisms (failover, recovery) be validated?

A) Use our existing DR testing / game day / chaos engineering practice — provide the reference. AI-DLC will document test scenarios that fit it.

B) No practice exists — AI-DLC should propose a DR testing schedule and chaos experiment plan for adoption. For this local app that means a short list of failure drills run once in Build and Test: stop Ollama mid-request, delete the index and rebuild, restart the container, slow model (timeout), malformed LLM output (Recommended)

C) Defer to the Operations phase — capture test scenarios now, execute during Operations.

X) Other (describe after [Answer]: tag below)

[Answer]: A: use the existing one but do refer to AI-DLC for a stronger mechanism

### Question 2: Model runtime failure (resilience pattern)
If Ollama stops or hangs during a session, every LLM step fails after 3 attempts of up to 60 seconds each, which could take 3 minutes.

A) A simple circuit breaker in the LLM Gateway (C21): after 3 failed calls in a row, mark the model unavailable for 30 seconds and fail new LLM requests at once with the "model runtime not reachable" message. Deterministic features (viewing the plan, form edits, validation) keep working (Recommended)

B) No breaker: each request goes through its own timeouts and retries

X) Other (please describe after [Answer]: tag below)

[Answer]: A: fail the new LLM request with the message of model runtime not reachable, so that the deterministic capabilities are stil working properly.

### Question 3: Overall deadline for the first plan (performance pattern)
Per-call timeouts alone do not keep the first plan under 90 seconds.

A) A deadline tracker for flow 1: if time runs out before the placement retries are used, skip the remaining retries and go straight to the Fixer; if it runs out before explanations, use a short template explanation built from the mapped skills and catalog data, marked as such. The student still gets a valid plan (Recommended)

B) No overall deadline; only per-call timeouts. Slow runs are reported by the evaluation runner

X) Other (please describe after [Answer]: tag below)

[Answer]: B: invoking Fixer after 3 retries irrespective of timeout duration is good.

### Question 4: Caching (performance pattern)
What may be cached to save time?

A) Read-only catalog data is cached for the app's lifetime (course records, rules, offering history, overlaps; LRU in memory). Per-session caches: the skill map for the current career goal and the embeddings of the student's avoided topics, cleared with the session. Nothing about a student is shared across sessions (Recommended)

B) Catalog data only; no per-session caches

C) No caching

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Have caches seperated for app's lifetime and session durations is better.

### Question 5: Model warm-up (performance pattern)
The first Ollama call after startup loads the model into memory, which can take 10 to 30 seconds and would count against the first plan.

A) At app startup, load FastEmbed and Chroma, and send one tiny request to Ollama to load the model; set Ollama `keep_alive` to 30 minutes in the requests. The deep health check reports "warming up" until it finishes (Recommended)

B) No warm-up; the README tells the user to run one `ollama run` command first

X) Other (please describe after [Answer]: tag below)

[Answer]: A: having a warming up call with the least no of tokens is advisable.

### Question 6: Concurrency (scalability pattern)
Sessions are in memory, so the app must run as one process.

A) One Uvicorn worker (async). One in-flight LLM request per session: a second chat or plan request from the same session while one runs gets a "still working on your last request" message. Across sessions, at most 2 LLM calls run at once (a semaphore), because one laptop runs the model (Recommended)

B) One worker, with no per-session or global limits beyond the rate limit

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 7: Prompt-injection defense (security pattern, NFR-4.8)
Course descriptions and student chat go into prompts. The code check (FR-4.5) and the validator (FR-6.7) are the main controls. What else is designed in?

A) Untrusted text goes into prompts inside clearly marked delimiters with an instruction to treat it as data; tools are read-only; the agent can only return structured proposals (Pydantic), never free actions; prompts are versioned files reviewed in code review (Recommended)

B) Only the code check and the validator

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Make sure all the prompts from free text are validated before it goes to an LLM 

### Question 8: Where the shared patterns live (logical components)
Several patterns are used by more than one unit (deadline tracker, circuit breaker, caches, concurrency limits).

A) LLM-related patterns (breaker, concurrency semaphore, warm-up, deadline tracker) in U4's LLM Gateway and Planning Graph; catalog cache in U1's `CatalogStore`; per-session caches and the session lock in U5's Session Store (C28). Settings for all of them in C1 (Recommended)

B) One new shared module `course_planner/resilience/` owned by Revanth, used by all units

X) Other (please describe after [Answer]: tag below)

[Answer]: B: having a shared module with customisable wrappers in specific modules is a good balance.

---

## Follow-up Questions (Step 5)

### Follow-up F1: Which existing resiliency practice (from Question 1)
Option A needs a reference to a practice the team already uses (a DR test, game day, or chaos routine). None is recorded in the repository or in the Inception documents, and the answer also asks AI-DLC for "a stronger mechanism".

A) There is no existing practice: use option B. AI-DLC proposes the failure drills, run once in Build and Test, with results recorded in the evaluation report and `audit.md` (Recommended)

B) There is an existing practice: give its name or link after [Answer]:, and AI-DLC adds drills on top of it

X) Other (please describe after [Answer]: tag below)

[Answer]: A: If none exists , let the AI-DLC propose the failure recovery mechanisms 

### Follow-up F2: 2 or 3 placement retries (from Question 3)
The answer says "invoking Fixer after 3 retries". The NFR Requirements the team approved set **2** placement retries (F2:B, NFR-S-PERF-1, `PLACEMENT_RETRIES=2`), and the 55-second budget is sized for 3 proposals in total (the first attempt plus 2 retries).

A) Keep 2 retries (3 proposals in total, the first attempt plus 2 retries), with no overall deadline. "3" in the answer meant 3 attempts in total (Recommended)

B) Change to 3 retries (4 proposals in total). This reopens the approved NFR Requirements: NFR-S-PERF-1, the setting default, and the 55-second step budget must be updated and re-approved

X) Other (please describe after [Answer]: tag below)

[Answer]: A 

### Follow-up F3: What "validated before it goes to an LLM" means (from Question 7)
All form and chat input already passes schema validation (type, maximum length, allowed formats; NFR-4.3) before any use.

A) Schema validation as in NFR-4.3, plus delimiters as in option A. No extra screening (Recommended for the deadline)

B) Same as A, plus a deterministic screen that looks for instruction-like phrases (for example "ignore previous instructions", "system prompt") in free text. A hit is logged as a count (not the text) and the text is still sent inside delimiters; it is not rejected

C) Same as B, but a hit is rejected with a message asking the student to rephrase

X) Other (please describe after [Answer]: tag below)

[Answer]: A
