# U3 Planner - Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (per unit)
**Unit**: U3 Planner (module `planner`), owner Timothy
**This plan is the single source of truth for U3 Code Generation.** Part 2 runs these steps in order and marks each one [x] when done.
**Date**: 2026-12-10

---

## 1. Unit Context

| Item | Value |
|---|---|
| Components | C15 Planning Models, C16 Offering and Credit Rules, C17 Plan Validator, C18 Plan Fixer, C19 Recommendation Ranker, C20 Plan Editor |
| Primary stories | US-1.3, US-4.1, US-6.1, US-6.2, US-6.3 |
| Contributing stories | US-1.1, US-1.2, US-1.4 (models, editor, validator), US-5.3 (ranker), US-7.1, US-7.3 (editor), US-8.1 (plan model) |
| Design inputs | `construction/u3-planner/functional-design/` (approved, with the credit-table change); `construction/shared/nfr-requirements/`; `construction/shared/nfr-design/` |
| Code location | `src/course_planner/planner/`, tests in `tests/unit/planner/` and `tests/property/planner/` (technical environment repository layout) |
| May import | `prereq`, `catalog`, standard library, Pydantic. Never `agent`, `langchain_*`, `langgraph`, `openai` (module boundary) |
| Owns | `StudentProfile`, `ConfirmedPrerequisites`, `Plan`, `PlannedCourse`, `OfferingStatus`, `Violation`, `FixResult`, `PlanConflict`, `RelaxOption`, `PlanChange`, `ProfileChange`, `EditResult`, `Recommendation`, `RankResult` |
| No database | U3 owns no tables and needs no migrations |
| Definition of done (`unit-of-work.md`) | Hypothesis invariants pass; incremental edits keep unaffected courses (FR-7.4); 90% line coverage on `planner` |

### Dependencies and their state (2026-12-10)
| Needs | From | State |
|---|---|---|
| `evaluate`, `Verdict`, `Status`, `Rule` types | U2 (Carey) | **Not built.** A tested version exists as Example 2 in `docs/technical-environment.md` |
| `StoredRule` type | U2 (contracts step) | Not built |
| `build_chain` | U2 (Carey) | Not built |
| `CatalogStore` (+ `similarity`, latest term) | U1 (Addis) | Not built |
| Project skeleton (`pyproject.toml`, package) | Shared | Not built |

---

## 2. Decision Needed Before Generation

### Question 1: How to build U3 before U1 and U2 exist
The code-generation rule says to implement only when the unit's dependencies are met. They are not.

A) **Ports plus the approved contract.**
   - U3 reaches U1 only through a `CatalogReader` Protocol in `planner/ports.py`. The real `CatalogStore` will match it without changes.
   - U3 reaches `build_chain` through an injected `ChainBuilder` callable (course, taken) → missing courses.
   - Step 2 adds U2's contract: `prereq/evaluator.py` copied from Example 2 (already reviewed, 10 tests passing), plus a types-only `StoredRule`. After that, Carey owns these files and may change them through the workflow.
   - Tests use an in-memory fixture catalog under `tests/support/`, replaced by U1's fixture catalog when it exists. The real evaluator is used, never a mock.
   - (Recommended: U3 can be built and fully tested now; the swap-in later is small)

B) Wait until U2's evaluator and the contracts step are committed, then generate U3

C) Generate U3 code now without tests that need U1 or U2, and add those tests later

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Timothy, 2026-12-10: "A, approve and start code generation")

The steps below assume **A**. If B or C is chosen, the plan is updated before generation.

---

## 3. Generation Steps

### Project setup (greenfield)
- [x] **Step 1: Project skeleton (shared, minimal).** Create:
  - `pyproject.toml`: project `course-planner`, Python `>=3.12,<3.13`, uv. Runtime dependency `pydantic>=2`. Dev dependencies `pytest`, `hypothesis`, `pytest-cov`, `ruff`, `mypy`. ruff, mypy (strict for `planner` and `prereq`), and pytest settings (`addopts = "-m 'not llm'"`, marker `llm`).
  - `src/course_planner/__init__.py`, `src/course_planner/planner/__init__.py`, `src/course_planner/prereq/__init__.py`
  - `tests/conftest.py` with the Hypothesis profiles `ci` (200 examples, derandomized) and `dev` (50), selected by `HYPOTHESIS_PROFILE`
  - `uv.lock`, created by `uv lock`

  Other units add their own dependencies later. Dockerfile, compose, `.env.example`, and `config.py` are not part of U3.

### U2 contract seed (decision A)
- [x] **Step 2: `src/course_planner/prereq/evaluator.py`.** Copy Example 2 from `docs/technical-environment.md` unchanged. Add `src/course_planner/prereq/rules.py` with the types-only `StoredRule` from `component-methods.md` C9. Export them from `prereq/__init__.py`. Add a header comment: "Owner U2 (Carey); seeded by U3 from the approved Example 2."

### Business logic (C15 to C20)
- [x] **Step 3: `planner/ports.py`.** The `CatalogReader` Protocol (`has_course`, `get_course`, `offering_terms`, `get_rule`, `forbidden_overlaps`, `similarity`, `latest_term`), the `CourseInfo` Protocol (`code`, `title`, `credits_min`, `credits_max`, `roster_url`), and the `ChainBuilder` type. `SearchHit` and `Skill` are minimal Protocols with only the fields U3 reads.
- [x] **Step 4: `planner/errors.py`.** `PlannerInputError` with a `public_message` from fixed templates (BR-ERR-1).
- [x] **Step 5: `planner/models.py` (C15).** All entities in `domain-entities.md`, with field constraints (credit range 1 to 30, min ≤ max, at most 80 codes, text at most 500, course-code pattern, horizon terms), `extra="forbid"`, and `StudentProfile.taken()`. Stories: US-1.1 to US-1.4, US-6.1.
- [x] **Step 6: `planner/terms.py` (C16).** `plan_terms`, `placeable_terms`, `extension_term`, `offering_status`, `term_credits`, `overlaps`; term ordering helpers. Rules BR-HOR, BR-OFF, BR-CRD-4, BR-OVL-1. Stories: US-6.1, US-6.2.
- [x] **Step 7: `planner/validator.py` (C17).** `validate_plan` per `business-logic-model.md` section 3, with all 14 violation kinds, a fixed output order, and template details. Rules BR-VAL, BR-PRQ, BR-PIN, BR-CRD-3. Stories: US-6.1, US-1.3, US-1.4.
- [x] **Step 8: `planner/fixer.py` (C18).** `fix_plan` per section 4 (clean-up, immovables, dependency-ordered placement, short-term filling with a bounded loop, final validation, conflict with relax options). Rules BR-FIX, BR-PIN-3 and 4, BR-HOR-5. Stories: US-6.1, US-6.3.
- [x] **Step 9: `planner/ranker.py` (C19).** `rank_candidates(hits_by_skill, profile, catalog, chain_builder, avoid_threshold)` returning `RankResult`, per section 5. The threshold is a parameter, so `planner` does not read settings. Fail-safe on a `similarity` error. Rules BR-RNK, BR-OVL-2 and 3, BR-ERR-4. Stories: US-4.1, US-5.3, US-1.3.
- [x] **Step 10: `planner/editor.py` (C20).** `apply_plan_change` and `apply_profile_change` per section 6, with `protected`, pin updates, and CR-1 confirm and unconfirm. Rules BR-EDT. Stories: US-7.1, US-7.3, US-1.4.
- [x] **Step 11: `planner/__init__.py` exports.** The public API listed in `unit-of-work.md` "Provides".

### Tests
- [x] **Step 12: Test support.**
  - `tests/support/fixture_catalog.py`: an in-memory `CatalogReader` with about 15 courses. It covers the cases the stories name: MATH 2940; CS 2110 with a forbidden overlap; a fall-only course; a course not offered in 2 years; a course with no history; a variable-credit course; AND, OR, and review-clause rules; a corequisite.
  - A simple `ChainBuilder` built on the real evaluator.
  - `tests/support/strategies.py`: Hypothesis generators for profiles, plans, and acyclic rule graphs over fixture codes (PBT-07).
- [x] **Step 13: Example-based unit tests** in `tests/unit/planner/`: `test_models.py`, `test_terms.py`, `test_validator.py`, `test_fixer.py`, `test_ranker.py`, `test_editor.py`. They cover the acceptance criteria of US-1.3, US-4.1, US-6.1, US-6.2, US-6.3 (`business-logic-model.md` section 8, PBT-10) plus each BR rule's edge cases. Names follow `test_<unit>_<behaviour>`.
- [x] **Step 14: Property-based tests** in `tests/property/planner/`: P-C15-1 to P-C20-5 (26 properties), including the stateful edit test P-C20-5 (PBT-06). Failing seeds are kept as `@example` cases (PBT-08).
- [x] **Step 15: Timing tests.** `tests/unit/planner/test_performance.py`: NFR-S-PERF-2 (validate plus fix under 1 s) and NFR-S-PERF-3 (ranking 200 candidates under 2 s), using `time.perf_counter` (TSD-2).

### Verification and documentation
- [x] **Step 16: Local check.** `uv sync`; `ruff check`; `ruff format --check`; `mypy src/course_planner/planner src/course_planner/prereq`; `pytest` with `--cov=src/course_planner/planner --cov-fail-under=90`. Fix failures. Record the results in the code summary. (The full CI gates run in Build and Test.)
- [x] **Step 17: `aidlc-docs/construction/u3-planner/code/code-summary.md`.** Files created; public API; how each story and rule maps to code and tests; the swap-in steps for U1's `CatalogStore` and U2's `build_chain`; test results.

### Not in this unit
- API layer, repository layer, frontend, database migrations, deployment artifacts: **N/A for U3.** Routes and templates are U5, services are U4, and storage is U1. Docker files are U5.

---

## 4. Story Traceability

| Story | Steps |
|---|---|
| US-1.3 Fixed courses, unavailable terms, interests | 5, 6, 7, 8, 9, 13 |
| US-4.1 Ranked recommendations | 9, 13, 14 |
| US-6.1 Valid multi-semester plan | 5, 6, 7, 8, 13, 14, 15 |
| US-6.2 Uncertain offering terms | 6, 7, 13 |
| US-6.3 What to relax | 8, 13, 14 |
| US-1.4, US-7.1, US-7.3 (contributing) | 5, 10, 13, 14 |

## 5. Estimated Scope
- About 9 source files (about 1,200 lines) and 12 test files (about 1,500 lines), plus the project skeleton.
- 17 steps. Steps 3 to 11 can't start until Steps 1 and 2 are done; Steps 12 to 15 need Steps 3 to 11.
