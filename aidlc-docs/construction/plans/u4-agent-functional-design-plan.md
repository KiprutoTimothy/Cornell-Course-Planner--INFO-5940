# U4 Agent and Services - Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (per unit)
**Unit**: U4 Agent and Services (module `agent`, including `agent/services/` and `agent/prompts/`), owner Revanth
**Components**: C21 LLM Gateway, C22 Prompt Library, C23 Skill Mapper, C24 Ingestion Parser, C25 Agent Tools, C26 Planning Graph, C27 Services (except ExportService, which is U5)
**Also owned by Revanth**: shared `resilience` module (LC-1 to LC-4) and U4 wrappers LC-5, LC-6 (`shared/nfr-design/logical-components.md`); Unit 0 model spike
**Primary stories**: US-2.1, US-2.2, US-2.3, US-2.4, US-7.1, US-7.2, US-7.3, US-7.4, US-10.4 (contributing: US-1.1 to US-1.4, US-3.1, US-4.1, US-5.3, US-6.1, US-6.3, US-10.1, US-10.3, US-11.2 to US-11.4)
**Inputs**: `unit-of-work.md` (U4), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C21 to C27), `services.md` (flows 1 to 4), `requirements.md` (FR-2, FR-4.5, FR-6.3, FR-6.6, FR-6.7, FR-7, NFR-1 to NFR-4), `docs/technical-environment.md` (LLM patterns, Example 4, Example 5), shared NFR Requirements and NFR Design, U3 code summary (public API, D1 to D9)
**Date**: 2026-12-16

**Scope boundary**: U4 designs and builds only its own modules. It does not change `catalog` (U1), `prereq` (U2), `planner` (U3), or `web` and `evaluation` (U5). Where U4 needs something from U1 or U2 that does not exist yet, U4 declares a port (structural type) and tests against a fake, the same way U3 did.

---

## Part 1: Planning Checklist

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, flows, U3 public API)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (section below)
- [x] Step 4: Store the plan
- [x] Step 5: Collect answers, check for ambiguity, add follow-up questions if needed (answers received 2026-12-16; follow-ups F1 to F3 in u4-agent-functional-design-clarification-questions.md answered A, A, A; no ambiguity left)

## Part 2: Generation Checklist (runs after the answers)

- [x] Step 6a: `domain-entities.md`: U4 models (`SessionState`, `Skill`, `SkillMap`, `GoalAssessment`, `CareerComparison`, `PlacementProposal`, `CourseExplanation`, `RevisionProposal`, `ToolContext`, `PlanningState`, `GraphDeps`, view models, typed errors), and the ports U4 consumes from U1 (`HybridSearch`, `GroundingCheck`, `CatalogStore`) and U2 (`build_chain`, `build_checklist`, `check_llm_parse`)
- [x] Step 6b: `business-rules.md`: goal assessment and follow-up rules (FR-2.1, FR-2.2); skill count and source rules (FR-2.3, FR-2.4); skill editing (FR-2.5); comparison (FR-2.6); "covered" rule (FR-2.7); grounding (FR-4.5); propose, validate, retry, fix (FR-6.3, RP-3); conflict and relax (FR-6.6); revision rules (FR-7.1 to FR-7.6); prompt delimiting (SEC-P-2); gateway retry, timeout, breaker, concurrency (RP-1, RP-2, SP-3); logging limits (NFR-4.2); input limits per method
- [x] Step 6c: `business-logic-model.md`: algorithms for each C21 to C27 method; the planning graph and revision graph (nodes, edges, routing functions); how each service method orders grounding, validation, and fixing; error handling and state rollback
- [x] Step 6d: Testable Properties section (PBT-01) for the deterministic parts of U4 and for `resilience`, each tagged with its PBT category, plus example-based cases from the U4 stories' acceptance criteria (PBT-10)
- [x] Step 6e: Validate content (Mermaid syntax, text alternatives) per `common/content-validation.md`
- [x] Step 6f: Extension compliance summary (Security, Resiliency, PBT)
- [x] Step 7: Present the completion message
- [x] Step 8: Get explicit approval (Revanth, 2026-12-16: "review completed , proceed")
- [x] Step 9: Log approval, mark Functional Design for U4 done in `aidlc-state.md`

`frontend-components.md` is not needed. U4 has no UI; the UI is in U5.

---

## Unit 0 Spike Result (2026-12-16)

Machine: Apple M4, 16 GB, Ollama 0.40.22, `qwen3:8b`, thinking off (`reasoning_effort: none`), model warm. OpenAI-compatible `/v1` endpoint, 20 runs per call type.

| Call | Median | p90 | Max | Valid |
|---|---|---|---|---|
| Structured output (skill map, 6 to 12 skills with reasons) | 33.0 s | 44.0 s | 47.4 s | 20/20 |
| Tool call (`search_courses`) | 3.9 s | 4.3 s | 5.8 s | 20/20 |

**Decision rule** (`unit-of-work.md` section 4): three structured calls in the first plan (skill map, placement, explanations) take about 99 s at the median, over the 90 s budget (NFR-1.1) even with no retries. **The rule triggers: U4 moves more steps into deterministic code.** Structured latency grows with output length, so the design must keep structured outputs short. This bears directly on Questions 8 and 9, and on Question 4 (reviewed careers skip the skill-map call entirely). Tool calling is fast and reliable, so the revision agent (Question 11) is not at risk.

Not yet measured: the team's other laptops (this result may not be from the fastest one).

---

## Questions

Answer each question by putting a letter (or text for X) after its `[Answer]:` tag. Where an option says "(Recommended)", it is the AI's suggestion, not a decision.

### Question 1: How U4 reaches U1 and U2 before their code exists
U1 (`catalog`) and most of U2 (`prereq`: chain builder, checklist builder, parse checks) are not written yet. U4 must not write their code.

A) U4 declares ports (Protocols) in `agent/ports.py` for `HybridSearch`, `GroundingCheck`, `build_chain`, `build_checklist`, and `check_llm_parse`, reusing U3's `CatalogReader`. Tests use in-test fakes built on the existing fixture catalog. The real classes are wired in when U1 and U2 land, with no U4 change if they match the ports (Recommended)

B) U4 waits for U1 and U2 before Code Generation

C) Same as A, but U4 also writes simple temporary versions of the missing U1 and U2 functions inside `agent/` until the real ones land

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Let the real classes add later

### Question 2: When a career goal counts as "vague" (FR-2.2)
A) First match the goal against the reviewed-career list (case-insensitive, ignoring punctuation). A match is specific. Otherwise one structured LLM call returns `specific` or `vague`; a vague result includes 2 to 3 follow-up questions and 3 suggested careers (Recommended)

B) Always ask the LLM, even for reviewed careers

C) A deterministic rule only (for example fewer than 3 words and no reviewed match means vague); the LLM only writes the follow-up questions

X) Other (please describe after [Answer]: tag below)

[Answer]: A : use the hybrid mentioned above

### Question 3: How many follow-up rounds before mapping anyway
A) At most 2 follow-up rounds. After that, the goal plus the answers are mapped as an AI-generated career, with a note that the goal was broad (Recommended)

B) Keep asking until the LLM says the goal is specific

C) One round only

X) Other (please describe after [Answer]: tag below)

[Answer]: B : Questions should make it logically deterministic

### Question 4: Which careers get a team-reviewed mapping (FR-2.4, B11:A)
The committed reviewed mappings JSON is drafted by a command and reviewed by the team.

A) 6 careers that cover the personas and evaluation profiles: health data scientist, AI product manager, machine learning engineer, data analyst, software engineer, quantitative analyst (Recommended)

B) Only the 2 MVP journey careers (health data scientist, AI product manager)

C) Whatever careers appear in U5's 10 evaluation profiles (list to be supplied by Erick)

X) Other (please describe after [Answer]: tag below)

[Answer]: C

### Question 5: When a skill is "covered" by completed courses (FR-2.7)
A) Deterministic: a skill is covered if a completed or in-progress course appears in the top 5 hybrid-search hits for that skill (no LLM) (Recommended)

B) The LLM decides, given the skill and the completed course titles; result passes grounding

C) Reviewed mappings list example courses per skill; a skill is covered if one of those is completed. For AI-generated mappings, use A

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 6: Skill-list rules for AI-generated mappings and edits (FR-2.3, FR-2.5)
A) LLM output must have 6 to 12 skills, each a name of at most 60 characters and a reason of at most 200; duplicate names (case-insensitive) are merged; out-of-range output counts as a failed attempt. Student edits may go from 1 to 15 skills, same limits (Recommended)

B) Same as A, but student edits must also stay within 6 to 12

C) No limits on student edits beyond the 50-item profile cap U3 already enforces

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 7: Career comparison output (FR-2.6)
A) One skill map per career (reviewed or AI-generated, labeled). Shared skills are computed in code by normalized name and shown as "shared"; the rest are "only in X". No plans are built (Recommended)

B) Same as A, but one LLM call groups skills that mean the same thing under different names

C) Only the side-by-side lists, no shared/unique marking

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 8: What the LLM decides in the first plan (FR-6.2, FR-6.3)
This is the step most affected by the Unit 0 spike result (90-second budget, NFR-1.1).

A) Code places fixed courses. The LLM receives the top ranked candidates (at most 15), the terms, and the credit range, and returns a structured placement (which candidates, which term). Validator, then up to 2 retries with the violations, then the Fixer (Recommended)

B) Code picks the courses (top ranked until credit ranges are full); the LLM only assigns terms

C) Decide after the spike: A if the spike shows the budget holds, B otherwise

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 9: Course explanations in the first plan (FR-4.2, Q28:C)
A) One structured LLM call for all placed courses at once, returning a short paragraph per course that must name at least one mapped skill; codes in the text pass grounding; a course with a missing or invalid explanation gets a template sentence built from its skills and verdict (Recommended)

B) One LLM call per course (as drawn in `services.md` Flow 1), which is slower

C) No LLM: template sentences only

X) Other (please describe after [Answer]: tag below)

[Answer]: B

### Question 10: Relaxing a constraint after a conflict (FR-6.6, `resolve_conflict`)
A) The student's choice (credit range, fewer courses, or an added semester) is applied to a copy of the profile or candidate list in code; then the flow re-enters at "propose plan" with the same ranked candidates; the profile change is kept only if a valid plan results (Recommended)

B) Same as A, but re-enter at the Fixer only, with no new LLM proposal

C) Re-run the whole first-plan flow from search

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 11: How the revision agent node is built (C26, B3:A)
`AgentExecutor` and `initialize_agent` are prohibited.

A) A custom LangGraph `StateGraph`: an agent node (chat model bound to the C25 tools), a `ToolNode`, and a route that loops until the model stops calling tools; `recursion_limit=25`; `InMemorySaver` with `thread_id` = session ID (Recommended)

B) LangGraph's prebuilt `create_react_agent` with the same tools and checkpointer

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 12: When a chat profile change counts as "explicit" (FR-7.3, Q30)
A) `propose_profile_change` must include a `quote` field; the service applies the change only if the quote appears in the student's message (case- and whitespace-insensitive) and the change touches only fields the quote mentions. Otherwise the service asks the student to confirm (Recommended)

B) The LLM sets an `explicit: true/false` flag and the service trusts it

C) Every profile change asks for confirmation

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 13: How many proposals per chat message (FR-7.1, FR-7.4)
A) Up to 3 `PlanChange` proposals and 1 `ProfileChange` per message, applied in order through U3's Plan Editor on one copy of the plan, then validated once. If any step fails, none is applied and the reason is explained (Recommended)

B) Exactly one proposal per message; anything more gets "please ask one change at a time"

C) No limit beyond the recursion limit

X) Other (please describe after [Answer]: tag below)

[Answer]: B: this way changes have sequentially so no confusion for student

### Question 14: Detecting "start over" (FR-7.5)
A) A read-only tool `request_replan()` the agent calls when the student explicitly asks; the service then re-runs Flow 1 with the same profile and skills. U5 may also offer a button that calls the same service method (Recommended)

B) Keyword match in code ("start over", "replan from scratch") before the agent runs

C) Both A and B

X) Other (please describe after [Answer]: tag below)

[Answer]: C

### Question 15: Two independent parses for the Ingestion Parser (C24, FR-5.2)
A) Two calls with the same prompt, thinking on, at temperature 0.7 with different seeds; both results go to U2's Parse Checks unchanged (Recommended)

B) Two different prompt variants (one rule-first, one example-first), temperature 0

C) Same prompt, temperature 0, two calls

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 16: Who defines `SessionState` and the view models
Services take `SessionState` and return view models (`services.md`). U5's Session Store holds the state; U5's templates render the views.

A) U4 defines `SessionState` (profile, skill map, plan, recommendations, pending conflict, pending profile-change confirmation) and all C27 view models in `agent/services/models.py`; U5 imports them. Changes go through the workflow (Recommended)

B) U5 defines them and U4 imports them (U4 would wait for U5)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 17: What happens to session state when an LLM call fails mid-flow (NFR-3.1)
A) Every service method works on a copy of `SessionState` and writes it back only on success; on a gateway error after 3 attempts (or an open breaker) it raises a typed `ModelUnavailableError` or `ModelOutputError` and the session is unchanged (Recommended)

B) Keep partial results (for example the skill map even if the plan failed)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 18: Property-based tests for U4 (PBT, full enforcement)
U4 is mostly LLM orchestration; PBT applies to its deterministic parts.

A) Properties for: prompt delimiting (escaped text can never close the data block; round-trip), grounding filter (output codes are a subset of catalog codes and of the input), skill merge (no duplicates, 1 to 15 items), comparison sets (shared and unique are disjoint and cover all skills), the quote rule in Q12, the graph routing functions (retry count never exceeds `PLACEMENT_RETRIES`; every path ends in a validated plan or a conflict), and `resilience` (breaker as a stateful test, retry attempt count, cache size bound). Everything else is example-based with a fake chat model (Recommended)

B) Same as A without the graph routing properties

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 19: Order of the Unit 0 spike and this design
Ollama and `qwen3:8b` are being installed on this machine now.

A) Run the spike before generating the design artifacts, record the result in `audit.md`, and use it to settle Question 8 (Recommended)

B) Generate the design now; run the spike during Code Generation

X) Other (please describe after [Answer]: tag below)

[Answer]: A
