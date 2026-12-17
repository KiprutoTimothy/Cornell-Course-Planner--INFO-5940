# U4 Agent and Services - Domain Entities

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U4 Agent and Services (module `agent`), owner Revanth
**Decisions used**: `u4-agent-functional-design-plan.md` Q1 to Q19 and `u4-agent-functional-design-clarification-questions.md` F1 to F3
**Rules**: see `business-rules.md`. **Algorithms**: see `business-logic-model.md`

All entities are Pydantic models (immutable where the service copies state). U4 defines its own entities and the C27 view models (Q16:A). It reuses U3 types (`StudentProfile`, `Plan`, `PlanChange`, `ProfileChange`, `PlanConflict`, `RelaxOption`, `RankResult`, `Recommendation`, `Violation`) without changing them.

---

## 1. Ports: What U4 Consumes From Other Units (Q1:A)

U4 declares these structural types in `agent/ports.py`. The real U1 and U2 classes are wired in when they land; U4 tests use in-test fakes built on the existing fixture catalog (`tests/support/fixture_catalog.py`). U4 writes no U1 or U2 logic.

| Port | Shape U4 relies on | Real implementation (owner) |
|---|---|---|
| `CatalogReader` | reused from `planner.ports` (has_course, get_course, offering_terms, get_rule, forbidden_overlaps, similarity, latest_term) | `CatalogStore` C5 (U1, Addis) |
| `SearchPort` | `query(text, top_k, min_level, max_level) -> list[SearchHitInfo]` | `HybridSearch` C7 (U1) |
| `SearchHitInfo` | `code`, `title`, `credits_max`, `roster_url` | U1 `SearchHit` |
| `GroundingPort` | `filter_codes(codes, source) -> GroundingResultInfo(kept, dropped)`; logs fabrication events | `GroundingCheck` C8 (U1) |
| `ChainPort` | `build_chain(target, taken, rule_for) -> object with missing courses` | `build_chain` C13 (U2, Carey) |
| `ChecklistPort` | `build_checklist(stored, taken, confirmed_clauses, loaded_subjects) -> Checklist` | `build_checklist` C14 (U2) |
| `ParseCheckPort` | `check_llm_parse(text, first, second, known_subjects, catalog_has) -> ParseCheckResult` | `check_llm_parse` C11 (U2) |

`agent/wiring.py` adapts `ChainPort` to U3's `ChainBuilder` (`(target, taken) -> missing codes`), as U3's `ports.py` expects.

## 2. Career and Skill Entities (C23)

| Entity | Fields | Constraints |
|---|---|---|
| `Skill` | `name: str`, `reason: str`, `covered: bool = False` | name 1 to 60 chars, reason at most 200 chars (Q6:A) |
| `SkillMap` | `career: str`, `skills: tuple[Skill, ...]`, `source: Literal["reviewed", "ai_generated"]`, `broad_goal: bool = False` | LLM output: 6 to 12 skills; after student edits: 1 to 15; names unique case-insensitively (BR-SKL) |
| `ReviewedMapping` | `career: str`, `aliases: tuple[str, ...]`, `skills: tuple[Skill, ...]` (6 to 12), `reviewed_by: str`, `reviewed_on: date` | One entry per reviewed career in the committed JSON (F2:A) |
| `GoalAssessment` | `status: Literal["specific", "vague"]`, `career: str \| None`, `questions: tuple[str, ...]`, `suggested_careers: tuple[str, ...]` | vague: 2 to 3 questions, exactly 3 suggestions; specific: `career` set (Q2:A) |
| `GoalState` | `goal: str`, `rounds: int`, `answers: tuple[str, ...]` | rounds 0 to 3 (F1:A) |
| `CareerComparison` | `maps: tuple[SkillMap, ...]`, `shared: tuple[str, ...]`, `only_in: dict[str, tuple[str, ...]]` | 2 to 3 maps; `shared` and every `only_in` set are disjoint and together cover all skill names (Q7:A) |

## 3. LLM Output Models (structured output, validated; invalid = failed attempt)

| Model | Fields | Used by |
|---|---|---|
| `SkillMapDraft` | `skills: list[Skill]` (6 to 12, no `covered`) | C23 `map_skills` (non-reviewed career) |
| `GoalAssessment` | as above | C23 `assess_goal` |
| `TermAssignment` | `assignments: list[Assignment(code, term)]` | Planning Graph `propose` node (F3:A: terms only) |
| `ExplanationBatch` | `items: list[Explanation(code, text)]`, text at most 400 chars | Planning Graph `explain` node (F3:A: one batched call) |
| `RuleDraft` | `rule: Rule` (U2 C9 type) | C24 Ingestion Parser |

## 4. Agent Entities (C25, C26)

| Entity | Fields | Notes |
|---|---|---|
| `ToolContext` | `catalog`, `search`, `grounding`, `chain`, `profile` (read-only copy), `plan` (read-only copy), `skills`, `min_level`, `max_level` | Bound into tools by `make_tools`; the LLM never passes these (technical environment Example 4) |
| `RevisionProposal` | `kind: Literal["plan", "profile", "replan"]`, `plan_change: PlanChange \| None`, `profile_change: ProfileChange \| None`, `quote: str` (at most 300 chars) | What a proposal tool returns; never applied by the tool (SEC-P-3) |
| `PlanningState` (graph state) | `profile`, `skill_map`, `hits_by_skill`, `ranked: RankResult`, `picked: tuple[str, ...]`, `proposal: Plan \| None`, `violations: tuple[Violation, ...]`, `attempts: int`, `plan: Plan \| None`, `conflict: PlanConflict \| None`, `fixer_changes` | Fields of `component-methods.md` C26, with `picked` added (F3:A) |
| `RevisionState` (graph state) | `messages`, `proposals: list[RevisionProposal]` | Checkpointed in `InMemorySaver`, `thread_id` = session ID |
| `GraphDeps` | `gateway`, `prompts`, `catalog`, `search`, `grounding`, `chain_builder`, `settings` | Injected; tests pass a fake chat model through the gateway |

## 5. Session and View Models (C27, Q16:A)

`SessionState` lives in U5's Session Store; U4 defines it in `agent/services/models.py`.

| Field | Type | Meaning |
|---|---|---|
| `profile` | `StudentProfile \| None` | U3 model |
| `goal` | `GoalState \| None` | Career goal and follow-up progress |
| `skill_map` | `SkillMap \| None` | Current skills (the names are copied into `profile.skills`, U3 D5) |
| `ranked` | `RankResult \| None` | Last recommendations |
| `picked` | `tuple[str, ...]` | Courses chosen for placement (kept for `resolve_conflict`) |
| `plan` | `Plan \| None` | Last validated plan only (FR-6.7) |
| `conflict` | `PlanConflict \| None` | Open conflict waiting for a relax choice |
| `pending_profile_change` | `ProfileChange \| None` | A chat profile change waiting for confirmation (BR-REV-5) |

View models (one per service method; fields are what U5 templates need): `ProfileView`, `CoursesView`, `ConstraintsView`, `ChecklistView`, `RecheckView`, `ConfirmedView`, `GoalView` (skills or follow-up questions), `SkillsView`, `ComparisonView`, `PlanView` (plan, recommendations, verdicts, offering warnings, advisory notice flag, fixer changes), `ConflictView` (summary, options), `ChainView`, `RevisionView` (answer text, updated plan or unchanged, change notes, confirmation request), `DeepHealth`. Input forms: `ProfileForm`, `ConstraintsForm`, `SkillEditForm`, `RelaxChoice`.

## 6. Typed Errors

| Error | Raised when | Public message (no details) |
|---|---|---|
| `ModelUnavailableError` | Breaker open, or connection failures after 3 attempts | "The model runtime is not reachable." plus the fix-it hint (NFR-3.2) |
| `ModelOutputError` | 3 attempts all gave invalid structured output | "The assistant could not produce a valid answer. Please try again." |
| `ServiceInputError` | Input fails a U4 limit (for example goal too long, 4 careers to compare) | Field-specific text (NFR-4.3) |
| `StateError` | A step is called out of order (for example `create_plan` with no skills) | "Please complete the previous step first." |

## 7. Relationships

- `SessionState.profile.skills` mirrors `SessionState.skill_map.skills[*].name` after every skill change.
- `PlanningState.picked` is a subset of `ranked.recommendations[*].code` plus missing chain courses and fixed courses.
- `SessionState.plan` is only ever set from a plan that returned no violations from `validate_plan` (BR-PLN-6).
- Each `RevisionProposal` maps to at most one U3 `PlanChange` or `ProfileChange` (Q13:B).
