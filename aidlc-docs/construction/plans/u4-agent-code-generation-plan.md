# U4 Agent and Services - Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (per unit)
**Unit**: U4 Agent and Services (module `agent`), owner Revanth; plus the shared `resilience` module (LC-1 to LC-4, owner Revanth)
**This plan is the single source of truth for U4 Code Generation.** Part 2 runs these steps in order and marks each one [x] when done.
**Date**: 2026-12-16

---

## 1. Unit Context

| Item | Value |
|---|---|
| Components | C21 LLM Gateway, C22 Prompt Library, C23 Skill Mapper, C24 Ingestion Parser, C25 Agent Tools, C26 Planning Graph, C27 Services (except ExportService); LC-1 to LC-6 |
| Primary stories | US-2.1, US-2.2, US-2.3, US-2.4, US-7.1, US-7.2, US-7.3, US-7.4, US-10.4 |
| Contributing stories | US-1.1 to US-1.4 (ProfileService), US-3.1 and US-11.4 (grounding in flows, delimited prompts), US-4.1, US-5.3, US-6.1, US-6.3 (planning graph, conflict flow), US-10.1 (Ingestion Parser), US-10.3 (services the evaluation runner calls), US-11.2 (no content in logs), US-11.3 (retries, timeouts, typed errors) |
| Design inputs | `construction/u4-agent/functional-design/` (approved 2026-12-16); `construction/shared/nfr-requirements/`; `construction/shared/nfr-design/`; Unit 0 spike result |
| Code location | `src/course_planner/agent/` (with `services/` and `prompts/`), `src/course_planner/resilience/`; tests in `tests/unit/agent/`, `tests/unit/resilience/`, `tests/property/agent/`, `tests/property/resilience/`, `tests/integration/agent/` |
| May import | `agent`: `catalog`, `prereq`, `planner`, `config`, `resilience`, LangGraph, langchain-core, langchain-openai, tenacity. `resilience`: `config` and the standard library only (logical-components.md section 1) |
| Example code followed | Example 3 (test style), Example 4 (agent tool), Example 5 (configuration values) in `docs/technical-environment.md` |
| No database | U4 owns no tables and needs no migrations |
| Definition of done (`unit-of-work.md`) | Agent tools read-only; proposals applied only by U3's Plan Editor and validated; integration tests with a fake chat model pass; `pytest -m llm` smoke checks pass against Ollama; 0 fabricated courses and the 90 s first plan are measured later by U5's evaluation runner |

### Boundaries (Revanth's instruction: "Do not interfere with others work")
- No file under `catalog/`, `prereq/`, `planner/`, `web/`, `evaluation/`, `config.py`, `tests/support/`, or `README.md` is created or changed.
- U4 tests **import** U3's `tests/support/fixture_catalog.py` read-only and wrap it in in-test fakes for the U4 ports.
- Shared files changed, as the AI-DLC workflow allows: `pyproject.toml` and `uv.lock` (approved libraries only, Step 1), `audit.md`, `aidlc-state.md` (U4 lines).

### Dependencies and their state (2026-12-16)
| Needs | From | State | How U4 handles it |
|---|---|---|---|
| U3 public API | U3 (Timothy) | Built, approved | Imported directly |
| `evaluate`, `Rule`, `StoredRule` | U2 contract (seeded by U3) | Built (types and evaluator) | Imported directly |
| `build_chain`, `build_checklist`, `check_llm_parse` | U2 (Carey) | Not built | Ports (`ChainPort`, `ChecklistPort`, `ParseCheckPort`); in-test fakes |
| `CatalogStore`, `HybridSearch`, `GroundingCheck` | U1 (Addis) | Not built | U3's `CatalogReader`, `SearchPort`, `GroundingPort`; in-test fakes |
| `Settings` (C1) | U1 (Addis) | Not built | See Question 1 |

---

## 2. Decision Needed Before Generation

### Question 1: Settings, which belong to U1 (`config.py`, C1)
The gateway needs the LLM settings (base URL, model, thinking switches, timeouts, breaker and concurrency values, `keep_alive`, `PLACEMENT_RETRIES`, `AVOID_SIMILARITY_THRESHOLD`). `config.py` is Addis's file, and you asked not to touch others' work.

A) **A U4 settings port.** `agent/config.py` defines `AgentConfig`, a frozen Pydantic model holding only the values U4 reads, with the documented defaults. It does not read `.env`. It is built from U1's `Settings` by one function `from_settings(settings)` once `config.py` exists; until then, tests and the smoke checks build `AgentConfig` directly. `resilience` takes plain values (attempts, timeout, threshold) as parameters, so it never imports `config` (Recommended)

B) Create `src/course_planner/config.py` now with the full `Settings` class from Example 5 plus the new settings, and tell Addis it is seeded (as U3 seeded U2's contract)

C) Wait for Addis's `config.py` before generating U4

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Revanth, 2026-12-16, from chat: "A")

The steps below assume **A**. If B or C is chosen, the plan is updated before generation.

---

## 3. Generation Steps

### Setup
- [x] **Step 1: Dependencies (approved libraries only).** Add to `pyproject.toml` `dependencies`: `langgraph>=1,<2`, `langchain-core>=1,<2`, `langchain-openai>=1,<2`, `tenacity>=9,<10` (all on the approved list in `docs/technical-environment.md` and `tech-stack-decisions.md`; no new library). Add `course_planner.agent.*` and `course_planner.resilience.*` to the mypy `strict` override. Run `uv lock` and `uv sync`.

### Shared `resilience` module (before the gateway needs it)
- [x] **Step 2: `resilience/` (LC-1 to LC-4).** `breaker.py` (`CircuitBreaker` with injectable clock: closed, open, half-open), `retry.py` (`retry_policy` wrapping tenacity: fixed attempts, backoff, retry-on predicate), `limits.py` (`ConcurrencyLimit`: async semaphore whose wait counts toward a deadline), `cache.py` (`LruCache`, `SessionCache`). Imports the standard library and tenacity only. Rules BR-GW-1 to BR-GW-3.
- [x] **Step 3: `resilience` tests.** `tests/unit/resilience/` examples; `tests/property/resilience/`: P-RES-1 (breaker as a Hypothesis stateful machine), P-RES-2, P-RES-3.

### `agent` foundation
- [x] **Step 4: `agent/errors.py`, `agent/config.py`, `agent/ports.py`.** Typed errors with fixed public messages (domain-entities section 6); `AgentConfig` (Question 1); the ports in domain-entities section 1 (R1).
- [x] **Step 5: `agent/models.py`.** U4 entities: `Skill`, `SkillMap`, `ReviewedMapping`, `GoalAssessment`, `GoalState`, `CareerComparison`, LLM output models (`SkillMapDraft`, `TermAssignment`, `ExplanationBatch`, `RuleDraft`), `RevisionProposal`. Field limits from BR-SKL, BR-GOL.

### Components
- [x] **Step 6: C22 `agent/prompts.py` and `agent/prompts/*.v1.txt`.** `load_prompt`, `Prompt.render(data)` with delimited, escaped data blocks (BR-GW-7). Prompt files: `assess_goal`, `map_skills`, `assign_terms`, `explain_courses`, `revision_agent`, `parse_prerequisite`. Story: US-11.4.
- [x] **Step 7: C21 `agent/gateway.py` (with LC-5 guard and LC-6 warm-up).** `LLMGateway.structured`, `chat_model`, `ping`, `warm_up`; breaker, retry, concurrency, timeout, thinking switch (`reasoning_effort: none` when off), `keep_alive`; content-free logging (BR-GW-1 to BR-GW-6). Story: US-10.4, US-11.3.
- [x] **Step 8: C23 `agent/skills.py`, `data/reviewed_skills/careers.json`, `scripts/draft_skill_mapping.py`.** `SkillMapper` per business-logic-model section 4 (BR-GOL, BR-SKL, BR-CMP). The JSON holds the 6 careers of F2:A, drafted with the draft command against local Ollama and marked `reviewed_by: "PENDING REVIEW"` until Revanth reviews them (BR-SKL-9: the AI does not mark its own drafts as reviewed). Stories: US-2.1, US-2.2, US-2.3, US-2.4.
- [x] **Step 9: C24 `agent/ingestion.py`.** `IngestionParser.parse_twice` (BR-ING). Story: US-10.1.
- [x] **Step 10: C25 `agent/tools.py`.** `make_tools(ctx)` with the 9 tools of business-logic-model section 7, following Example 4 (factory-bound limits, clamped inputs, read-only). Stories: US-7.1 to US-7.4.
- [x] **Step 11: C26 `agent/graph.py` and `agent/wiring.py`.** Planning graph (search, rank, pick, assign terms, ground, validate, retry, fix, explain) with pure routing functions `after_validate` and `after_fix`; revision graph (custom `StateGraph`, `ToolNode`, `InMemorySaver`, `recursion_limit=25`); `wiring.py` adapts `ChainPort` to U3's `ChainBuilder` (R4, R5). Stories: US-6.1, US-6.3, US-7.1 to US-7.4.
- [x] **Step 12: C27 `agent/services/`.** `models.py` (`SessionState`, forms, view models), `profile.py`, `career.py`, `planning.py`, `revision.py` (with `confirm_profile_change`, R3), `health.py`. Copy-then-commit state handling (BR-SVC-1); grounding and validation inside the service (BR-SVC-3). Stories: all U4 primary stories plus US-1.1 to US-1.4.
- [x] **Step 13: `agent/__init__.py` and `agent/services/__init__.py` exports.** The public API in `unit-of-work.md` U4 "Provides".

### Tests
- [x] **Step 14: Test support for U4.** `tests/unit/agent/fakes.py`: a scripted fake chat model (LangChain `GenericFakeChatModel`-style, returning queued structured outputs and tool calls), fake `SearchPort`, `GroundingPort`, `ChainPort`, `ChecklistPort`, `ParseCheckPort` built on U3's fixture catalog (imported, not changed).
- [x] **Step 15: Example-based unit tests** in `tests/unit/agent/`: `test_prompts.py`, `test_gateway.py`, `test_skills.py`, `test_ingestion.py`, `test_tools.py`, `test_graph.py`, `test_services_*.py`. They cover the acceptance criteria of the U4 stories (business-logic-model section 9, PBT-10) and DR-4 (invalid JSON and non-catalog codes from the fake model). Names follow `test_<unit>_<behaviour>`.
- [x] **Step 16: Property-based tests** in `tests/property/agent/`: P-C22-1, P-C22-2, P-C23-1 to P-C23-4, P-C26-1 to P-C26-3, P-C27-1, P-C27-2. Failing seeds kept as `@example` cases (PBT-08).
- [x] **Step 17: Integration tests** in `tests/integration/agent/`: both MVP journeys (Maya, Daniel) through the services with the fake chat model and the fixture catalog: goal, skills, first plan, chat move to Fall 2027, "why" question, start over.
- [x] **Step 18: Real-model smoke tests** in `tests/integration/agent/test_llm_smoke.py`, marked `@pytest.mark.llm`: one structured call, one goal assessment, one revision tool call, against local Ollama.

### Check and document
- [x] **Step 19: Local check.** `uv sync`; `ruff check`; `ruff format --check`; `mypy src/course_planner/agent src/course_planner/resilience`; `pytest` (whole suite, so U3's 132 tests still pass) with coverage reported for `agent` and `resilience`; `pytest -m llm` with Ollama running. Fix failures in U4 code only. Record results in the code summary.
- [x] **Step 20: `aidlc-docs/construction/u4-agent/code/code-summary.md`.** Files created; public API; story and rule mapping to code and tests; swap-in steps for U1 (`CatalogStore`, `HybridSearch`, `GroundingCheck`, `Settings`) and U2 (`build_chain`, `build_checklist`, `check_llm_parse`); interface refinements R1 to R7 for the contracts step; test results.

---

## 4. Story Traceability

| Story | Steps |
|---|---|
| US-2.1 Map my career goal to skills | 8, 12, 15, 17 |
| US-2.2 Vague goal follow-ups | 8, 12, 15 |
| US-2.3 Edit my skill list | 8, 12, 15, 16 |
| US-2.4 Compare 2 to 3 careers | 8, 12, 15, 16 |
| US-7.1 Change my plan in chat | 10, 11, 12, 15, 17 |
| US-7.2 Ask why a course is in my plan | 10, 11, 12, 15, 17 |
| US-7.3 Update profile or skills in chat | 10, 11, 12, 15, 16 |
| US-7.4 Start over | 11, 12, 15, 17 |
| US-10.4 Setup, model choice, diagnosis | 7, 12 (health), 15, 18 |
| Contributing (US-1.x, 3.1, 4.1, 5.3, 6.1, 6.3, 10.1, 10.3, 11.2 to 11.4) | 6, 7, 9, 11, 12, 15, 17 |

## 5. Estimated Scope

About 20 source files (roughly 1,500 to 2,000 lines) and 15 test files. `resilience` is small (about 200 lines). The largest parts are the planning graph and the services. U4 starts at 0% coverage; the target follows the technical environment (70% overall; the 90% gate applies to `catalog`, `prereq`, `planner` only).
