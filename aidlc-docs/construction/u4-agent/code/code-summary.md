# U4 Agent and Services - Code Summary

**Stage**: CONSTRUCTION - Code Generation (Part 2 complete)
**Unit**: U4 Agent and Services (module `agent`) and the shared `resilience` module, owner Revanth
**Plan**: `aidlc-docs/construction/plans/u4-agent-code-generation-plan.md` (Steps 1 to 20)
**Date**: 2026-12-16

---

## 1. Files Created

| Path | Purpose |
|---|---|
| `src/course_planner/resilience/` (`breaker.py`, `retry.py`, `limits.py`, `cache.py`) | LC-1 to LC-4: circuit breaker, retry with per-attempt timeout, concurrency limit, LRU and session caches. Standard library and tenacity only |
| `src/course_planner/agent/config.py` | `AgentConfig` settings port and `from_settings` (code generation Q1:A) |
| `src/course_planner/agent/errors.py` | Typed errors with fixed public messages |
| `src/course_planner/agent/ports.py` | Ports for U1 (`SearchPort`, `GroundingPort`) and U2 (`ChainPort`, `ChecklistPort`, `ParseCheckPort`); reuses U3's `CatalogReader` |
| `src/course_planner/agent/models.py` | U4 entities and LLM output models |
| `src/course_planner/agent/prompt_library.py`, `agent/prompts/*.v1.txt` | C22: 6 versioned prompts; delimited, escaped data blocks |
| `src/course_planner/agent/gateway.py` | C21 with LC-5 guard and LC-6 warm-up |
| `src/course_planner/agent/skills.py` | C23 Skill Mapper |
| `src/course_planner/agent/ingestion.py` | C24 Ingestion Parser |
| `src/course_planner/agent/tools.py` | C25: 9 read-only tools |
| `src/course_planner/agent/graph.py`, `agent/wiring.py` | C26: planning graph, revision graph, chain adapter |
| `src/course_planner/agent/services/` | C27: `models.py`, `profile.py`, `career.py`, `planning.py`, `revision.py`, `health.py` |
| `data/reviewed_skills/careers.json` | 6 career mappings drafted by the local model, all `PENDING REVIEW` |
| `scripts/draft_skill_mapping.py` | Drafts mappings for team review; `--collect` merges drafts |
| `tests/unit/resilience/`, `tests/property/resilience/` | 19 tests, including the breaker as a stateful machine |
| `tests/unit/agent/` (`fakes.py`, `scenario.py`, 7 test files) | Example-based tests; scripted fake chat model |
| `tests/property/agent/test_agent_properties.py` | P-C22-1 to P-C27-2 |
| `tests/integration/agent/test_journeys.py`, `test_llm_smoke.py` | Both MVP journeys; 3 real-model smoke checks (`-m llm`) |

Shared files changed: `pyproject.toml` (langgraph, langchain-core, langchain-openai, tenacity, all on the approved list; `agent` and `resilience` added to mypy strict), `uv.lock`. No file of U1, U2, U3, or U5 was changed.

## 2. Public API

`course_planner.agent`: `AgentConfig`, `from_settings`, `LLMGateway`, `SkillMapper`, `load_reviewed`, `IngestionParser`, `make_tools`, `ToolContext`, `GraphDeps`, `build_planning_graph`, `build_revision_graph`, `chain_builder_from`, `load_prompt`, `Prompt`, and the errors.
`course_planner.agent.services`: `ProfileService`, `CareerService`, `PlanningService`, `RevisionService`, `HealthService`, `SessionState`, forms, and views.

Every service method returns `(new_state, view)` (refinement R8 below). U5 stores the new state only when the call succeeds.

## 3. Differences From the Design (for the contracts step and U5)

| ID | Difference | Reason |
|---|---|---|
| R1 to R7 | As listed in `functional-design/business-logic-model.md` section 1 | Approved with the functional design |
| R8 | Service methods return `(SessionState, view)` instead of mutating the state | Immutable state makes BR-SVC-1 (no change on failure) automatic |
| R9 | `RevisionService.end_session(session_id)` drops the conversation from `InMemorySaver` | U5's Session Store calls it on expiry or eviction (FR-1.7) |
| R10 | Prompt module is `agent/prompt_library.py` (plan said `agent/prompts.py`) | Name clash with the `agent/prompts/` folder of text files |
| R11 | The tool is named `validate_current_plan` (design: `validate_plan`) | Avoids shadowing U3's `validate_plan` |
| R12 | `IngestionParser.parse_twice(course, text)` takes the course code | The prompt needs it for clause IDs |
| R13 | `ChainPort` reads U2's `PrereqChain.missing_courses` | Confirmed against Carey's U2 code after rebasing onto main; `tests/unit/agent/test_wiring.py` runs the real `build_chain` through the adapter |
| R14 | **BR-PLN-4 changed during generation** (Revanth, "fix it then"): picks include untaken corequisites, and picking stops at the middle of the credit range | Testing showed both old rules caused frequent avoidable conflicts. 3 of 3 test scenarios now plan (before: 1 of 3) |
| R15 | Invalid structured output does not count as a breaker failure | The model answered, so the runtime is reachable; only connection and timeout failures open the breaker (RP-2) |

## 4. Swap-in Steps When Other Units Land

1. **U1 `Settings`**: `AgentConfig = from_settings(settings)`. Any new setting U1 adds with the same name is picked up.
2. **U1 `CatalogStore`, `HybridSearch`, `GroundingCheck`**: pass them as `GraphDeps.catalog`, `.search`, `.grounding`, and to `SkillMapper` and `ProfileService`. No U4 change if they match the ports.
3. **U2 `build_chain`**: `chain_builder_from(build_chain, catalog)` gives `GraphDeps.chain_builder`.
4. **U2 `build_checklist`, `check_llm_parse`**: pass `build_checklist` to `ProfileService`; U1's ingestion script sends `IngestionParser.parse_twice` output to `check_llm_parse`.
5. **U5**: build the services once at startup, call `LLMGateway.warm_up()` (LC-6) and `HealthService.startup_check()`, keep `SessionState` per session, call `RevisionService.end_session` on session end.

## 5. Story and Rule Traceability

| Story | Code | Tests |
|---|---|---|
| US-2.1, US-2.2 | `skills.py`, `services/career.py` (BR-GOL, BR-SKL) | `test_skills.py`, `test_services.py`, journeys |
| US-2.3 | `CareerService.edit_skills` (BR-SKL-6) | `test_services.py`, P-C23-1, P-C23-2 |
| US-2.4 | `SkillMapper.compare`, `compare_sets` (BR-CMP) | `test_skills.py`, P-C23-3 |
| US-7.1, US-7.3 | `services/revision.py` (BR-REV-4 to 7), `tools.py` | `test_services.py`, `test_tools.py`, P-C27-1, Maya journey |
| US-7.2 | `RevisionService.handle_message` (BR-REV-8) | `test_services.py`, Maya journey |
| US-7.4 | `is_start_over`, `request_replan` (BR-REV-2) | `test_services.py`, Daniel journey |
| US-10.4 | `gateway.py`, `services/health.py` (BR-GW, BR-SVC-5) | `test_gateway.py`, `test_services.py`, smoke tests |
| US-6.1, US-6.3 (contributing) | `graph.py`, `services/planning.py` (BR-PLN, BR-CON) | `test_graph.py`, P-C26-1 to 3 |
| US-10.1 (contributing) | `ingestion.py` (BR-ING) | `test_ingestion.py` |
| US-11.2 to US-11.4 (contributing) | content-free logs, typed errors, `prompt_library.py`, grounding | `test_gateway.py` (caplog), `test_prompts.py`, P-C22-1, P-C22-2 |

## 6. Findings During Generation

| Finding | Action |
|---|---|
| `pick_courses` left out corequisites and stopped at the credit minimum, so most first plans ended in conflicts | Fixed on Revanth's instruction; BR-PLN-4 updated (R14) |
| `escape()` in the prompt library left a working `<<<` delimiter for runs of 4 or more `<` (found by the property tests) | Fixed: escaping repeats until no delimiter is left; P-C22-1 and P-C22-2 pass with `@example("<<<<<")` |
| All 6 reviewed careers are `PENDING REVIEW`, so every career is currently mapped live (about 33 s each on the spike laptop) | **Open: Revanth reviews `data/reviewed_skills/careers.json`** and sets `reviewed_by` and `reviewed_on` |

## 7. Local Check Results (Step 19, 2026-12-16)

| Check | Result |
|---|---|
| `uv sync` | OK |
| `ruff check .` | All checks passed |
| `ruff format --check` | All Python files formatted (3 Markdown design docs owned by others would be reformatted; untouched) |
| `mypy` on `agent`, `resilience`, `planner`, `prereq` (strict) | Success: no issues in 36 source files |
| `pytest` (`HYPOTHESIS_PROFILE=ci`) | 340 passed (U3 132, resilience 19, agent unit and property 187, integration 2) |
| Coverage | `agent` and `resilience` 50 to 100% per file, 97% total with `planner` and `prereq`; lowest: `wiring.py` 50% (only used once U2 lands), `services/planning.py` 83% |
| `pytest -m llm` (Ollama, `qwen3:8b`, M4) | 3 passed in 111 s |
