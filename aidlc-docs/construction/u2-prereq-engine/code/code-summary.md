# U2 Prerequisite Engine - Code Summary

**Stage**: CONSTRUCTION - Code Generation (Part 2)
**Unit**: U2 Prerequisite Engine, owner Carey
**Plan**: `aidlc-docs/construction/plans/u2-prereq-engine-code-generation-plan.md`
**Date**: 2026-12-16

---

## 1. Files

### Source (`src/course_planner/prereq/`)
| File | Component | Status | Content |
|---|---|---|---|
| `codes.py` | shared | Created | Code and clause-ID patterns, `codes_in_text`, `clause_slug`, `clause_key`, `MAX_RULE_TEXT` |
| `evaluator.py` | C9, C12 | Modified (seeded by U3) | `ReviewFlag.clause_id` format; `Verdict.assumptions`; `evaluate(..., assumptions=())`; reasons once each. Evaluation logic unchanged |
| `rules.py` | C9 | Modified (seeded by U3) | `StoredRule` unchanged; added `evaluate_stored`, `codes_in_rule`, `clauses_in_rule`, `simplify`, `canonical`, `logic_key`, `assign_clause_ids`, `format_rule` |
| `parser.py` | C10 | Created | `parse_pattern`, `parse_simple`, `pattern_stored_rule`, `PatternParse` |
| `checks.py` | C11 | Created | `check_llm_parse`, `ParseCheckResult`, `CHECK_NAMES` |
| `chain.py` | C13 | Created | `build_chain`, `PrereqChain`, `ChainCourse`, `ChainClause`, `ChainGroup` |
| `checklist.py` | C14 | Created | `build_checklist`, `Checklist`, `ChecklistItem` |
| `__init__.py` | | Modified | Public API (40 names); every name U3 imports is still exported |

### Tests
| File | Content |
|---|---|
| `tests/support/prereq_strategies.py` | Generators: codes (8 core subjects plus PHYS, AEM), real clause texts, recursive rules, acyclic and cyclic catalogs, `shuffle` |
| `tests/unit/prereq/test_rules.py`, `test_evaluator.py`, `test_parser.py`, `test_checks.py`, `test_chain.py`, `test_checklist.py` | Example-based tests: every story case in business-logic-model.md section 9, the Example 3 cases, the README catalog examples, and the U3 `ChainBuilder` adapter |
| `tests/unit/prereq/test_performance.py` | NFR-S-PERF-4, NFR-U2-1, NFR-U2-2 |
| `tests/property/prereq/test_*_properties.py` (6 files) | P-C9-1 to P-C14-5 (31 properties) |

---

## 2. Local Check Results (2026-12-16)

| Check | Result |
|---|---|
| `ruff check src tests` | Pass |
| `ruff format --check src tests` | Pass |
| `mypy src/course_planner/planner src/course_planner/prereq` (strict) | Pass, no issues in 17 files |
| `pytest`, `HYPOTHESIS_PROFILE=ci`, whole repository | **277 passed** (U3's 132 unchanged and passing; U2 145) |
| Coverage, `prereq` | **99%** (gate 90%) |
| Timing | `evaluate` on a 40-leaf rule well under 50 ms; `build_chain` on the fixture catalog about 0.03 ms per target; parser on 1,000-character adversarial text under 50 ms |
| Stress, 2,000 examples each, no example database | Pass: all five P-C13 chain properties (brute-force oracle included), P-C10-1, P-C10-3, P-C11-1, P-C12-7 (three-valued oracle), P-C9-3 |

Not yet measured: verdict agreement on the 40 labeled cases (NFR-2.2). It needs U5's evaluation runner and cases.

---

## 3. Differences From component-methods.md (for the contracts step)

| # | Change | Reason |
|---|---|---|
| E1 | `evaluate` takes optional `assumptions` and returns them in `Verdict.assumptions`; new `evaluate_stored(stored, taken, confirmed_clauses)` | FR-5.6 note must reach the verdict (Q8:A). Existing calls keep working |
| E2 | `ReviewFlag.clause_id` must match `^[a-z0-9]+(-[a-z0-9]+)*$`, at most 48 characters | U3 D9: clause IDs must never look like course codes. All U3 fixtures already comply |
| E3 | `CourseReq.code` stays a plain string, not the `CourseCode` pattern type | So C11 can report a malformed LLM code as `code_format` instead of failing validation |
| E4 | `ParseCheckResult` adds `rule`: the first parse, simplified, with clause IDs assigned | Ingestion stores this rule (BR-CHK-8); LLM-made clause IDs are always replaced |
| E5 | `parse_pattern(text) -> PatternParse` and `pattern_stored_rule(course, kind, text)` next to `parse_simple` | `parse_simple` returns only a rule, so the FR-5.6 note needs a second form |
| E6 | `PrereqChain`, `ChecklistItem.context` defined | Shapes were not fixed in Application Design (domain-entities.md sections 6 and 7) |
| E7 | Verdict reasons are listed once each | Two "or equivalent" clauses gave the same reason twice |

`docs/technical-environment.md` Example 2 does not show E1 and E2 yet (owner Revanth, already an open item for CR-1).

---

## 4. Requests to Other Units

| Unit | Request |
|---|---|
| U1 (Addis) | `scripts/ingest_roster.py`: call `pattern_stored_rule`; when it returns None, get two LLM parses from U4 and store `check_llm_parse(...).rule` with `verified` and `method="llm"`. Pass `CatalogStore.has_course` as `catalog_has` and the configured subjects as `known_subjects`. Print the ingestion summary from `CHECK_NAMES` |
| U3 (Timothy) | Optional: in `validator.prereq_verdict` and `coreq_verdict`, call `evaluate_stored(stored, taken, confirmed)` instead of `evaluate(...)`, so plan verdicts carry the FR-5.6 note. One-line change each; U3 tests are unaffected |
| U4 (Revanth) | `chain_builder = lambda code, taken: build_chain(code, taken, rule_for).missing_courses` (shown working in `test_chain.py`); `ProfileService.get_checklist` uses `build_checklist`; `PlanningService.prerequisite_chain` uses `build_chain`. The LLM output schema for ingestion should not reuse `ReviewFlag` directly (E2), or should let `check_llm_parse` replace IDs |
| U5 (Erick) | Run the 40 prerequisite cases through `evaluate_stored` for NFR-2.2 once the runner exists |

---

## 5. Story and Rule Traceability

| Story | Code | Tests |
|---|---|---|
| US-5.1 | `evaluator`, `rules.evaluate_stored`, `parser` (assumption note) | `test_evaluator`, `test_parser`; P-C12-*, P-C10-4 |
| US-5.2 | `evaluator` (clauses, unverified), `checks`, `checklist` (unverified) | `test_evaluator`, `test_checks`, `test_checklist`; P-C11-*, P-C14-4 |
| US-5.3 | `chain` | `test_chain`; P-C13-* |
| US-1.4 | `checklist`, clause IDs, confirmed clauses in `evaluator` | `test_checklist`, `test_evaluator`; P-C14-*, P-C12-4, P-C12-5, P-C9-5 |
| US-10.1 | `parser`, `checks` | `test_parser`, `test_checks`; P-C10-*, P-C11-* |

## 6. Unit Definition of Done (`unit-of-work.md`, U2)

| Item | Status |
|---|---|
| All Hypothesis invariants in the technical environment for the evaluator and rule model, plus the CR-1 property | Done (P-C12-1 to P-C12-5, P-C9-1) |
| Verdict agreement on the 40 labeled cases, at least 90% | Waiting on U5's runner |
| 90% line coverage on `prereq` | Done (99%) |
