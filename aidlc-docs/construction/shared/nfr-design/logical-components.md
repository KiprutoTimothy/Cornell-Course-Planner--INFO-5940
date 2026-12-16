# Shared NFR Logical Components

**Stage**: CONSTRUCTION - NFR Design
**Scope**: All units
**Decisions used**: `construction/plans/shared-nfr-design-plan.md` Q1 to Q8 and F1 to F3
**Patterns**: see `nfr-design-patterns.md`

---

## 1. New Shared Module: `course_planner/resilience/` (Q8:B)

A shared module holds generic primitives; each unit wraps them in a thin, unit-specific wrapper ("customisable wrappers in specific modules").

- **Owner**: Revanth (built in the contracts step or first in U4 Code Generation, before other units need it)
- **May import**: `config` only. No `langchain_*`, `langgraph`, `openai`, `httpx`, or FastAPI, so `catalog`, `prereq`, and `planner` can use it and stay model-free
- **Imported by**: all modules
- **Module boundary update**: add a `resilience` row to the module table in `docs/technical-environment.md` (Revanth, contracts step)

| ID | Primitive | Interface (sketch) | Pattern |
|---|---|---|---|
| LC-1 | `CircuitBreaker` | `call(fn)`, `state` (`closed`, `open`, `half_open`), `record_success()`, `record_failure()`; clock injectable for tests | RP-2 |
| LC-2 | `retry_policy` | Wraps tenacity: fixed attempts, backoff, timeout per attempt; settings-driven | RP-1 |
| LC-3 | `ConcurrencyLimit` | Async semaphore with a timeout that counts toward the caller's deadline | SP-3 |
| LC-4 | `LruCache` and `SessionCache` | `get`, `put`, `clear`; `SessionCache` keyed by session ID and cleared on session end | PP-1 |

## 2. Unit Wrappers

| ID | Component | Unit | Uses | What it adds |
|---|---|---|---|---|
| LC-5 | LLM Gateway guard (C21) | U4 | LC-1, LC-2, LC-3 | One breaker per model endpoint; 60 s timeout; 3 attempts; global limit of 2; `keep_alive`; maps errors to the "not reachable" message |
| LC-6 | Warm-up runner | U4 (called by U5 at startup) | LC-5 | One-token request at startup; sets the "warming up" health state |
| LC-7 | Catalog app cache | U1 (`CatalogStore`) | LC-4 | LRU over course records, rules, offering history, overlaps, course embeddings |
| LC-8 | Session Store (C28) extension | U5 | LC-4 | 21-session cap with oldest-idle eviction; per-session lock (SP-2); owns the session cache (skill map, avoided-topic embeddings) |
| LC-9 | Health Checks (C31) extension | U5 | LC-5, LC-6 | Reports "warming up" and "model circuit open" |

Existing components are unchanged apart from these wrappers: Security Middleware (C29), Error Handler (C32), Grounding Check (C8), Planning Graph (C26, with `PLACEMENT_RETRIES=2`).

## 3. Component Diagram

```mermaid
flowchart LR
    subgraph RES["resilience (shared)"]
        CB["LC-1 CircuitBreaker"]
        RT["LC-2 retry_policy"]
        CL["LC-3 ConcurrencyLimit"]
        CA["LC-4 LruCache and SessionCache"]
    end
    subgraph U4["agent (U4)"]
        GW["LC-5 LLM Gateway guard"]
        WU["LC-6 Warm-up runner"]
    end
    subgraph U1["catalog (U1)"]
        CC["LC-7 Catalog app cache"]
    end
    subgraph U5["web (U5)"]
        SS["LC-8 Session Store"]
        HC["LC-9 Health Checks"]
    end
    OL[("Ollama on host")]

    GW --> CB
    GW --> RT
    GW --> CL
    GW --> OL
    WU --> GW
    CC --> CA
    SS --> CA
    HC --> GW
    HC --> WU
```

**Text alternative**: The shared `resilience` module holds four primitives: CircuitBreaker (LC-1), retry_policy (LC-2), ConcurrencyLimit (LC-3), and the caches (LC-4). In U4, the LLM Gateway guard (LC-5) uses the breaker, the retry policy, and the concurrency limit, and is the only component that calls Ollama on the host; the warm-up runner (LC-6) calls the gateway. In U1, the catalog app cache (LC-7) uses the cache primitive. In U5, the Session Store (LC-8) uses the cache primitive, and the Health Checks (LC-9) read the gateway's breaker state and the warm-up state.

## 4. Configuration (added to `Settings` and `.env.example`)

| Setting | Default | Validation |
|---|---|---|
| `PLACEMENT_RETRIES` | 2 | 0 to 3 |
| `AVOID_SIMILARITY_THRESHOLD` | 0.7 | 0.0 to 1.0 |
| `MAX_SESSIONS` | 21 | 1 to 100 |
| `LLM_MAX_CONCURRENCY` | 2 | 1 to 4 |
| `BREAKER_FAILURE_THRESHOLD` | 3 | 1 to 10 |
| `BREAKER_RESET_SECONDS` | 30 | 5 to 300 |
| `OLLAMA_KEEP_ALIVE` | `30m` | Ollama duration format |

## 5. Work Items for Other Units

| Item | Owner | When |
|---|---|---|
| Build `resilience` (LC-1 to LC-4) with unit and property tests (breaker as a stateful test) | Revanth | Before U4 and U5 Code Generation need it |
| Add `resilience` to the module table and the settings above to `docs/technical-environment.md` | Revanth | Contracts step |
| LC-7 inside `CatalogStore` | Addis | U1 Code Generation |
| LC-8, LC-9 | Erick | U5 Code Generation |
| LC-5, LC-6 | Revanth | U4 Code Generation |
| Run drills DR-1 to DR-8 | Erick (QA), with all | Build and Test |
