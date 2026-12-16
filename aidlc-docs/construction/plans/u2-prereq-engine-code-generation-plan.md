# U2 Prerequisite Engine - Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (per unit)
**Unit**: U2 Prerequisite Engine (module `prereq`), owner Carey
**Design**: `aidlc-docs/construction/u2-prereq-engine/functional-design/` (plan answers Q1 to Q10, AI interpretation)
**Date**: 2026-12-16

This plan is the single source of truth for U2 Code Generation.

---

## Unit Context

| Item | Value |
|---|---|
| Workspace | Repository root; application code in `src/course_planner/prereq/`, tests in `tests/unit/prereq/` and `tests/property/prereq/`, shared generators in `tests/support/` |
| Project type | Greenfield modular monolith (code-generation.md: `src/{unit}/`, `tests/{unit}/`) |
| Primary stories | US-1.4, US-5.1, US-5.2, US-5.3; contributing US-10.1 (ingestion), US-4.1 (U3 ranking) |
| Existing U2 code | `evaluator.py`, `rules.py`, `__init__.py` seeded by U3 (technical environment Example 2, types-only `StoredRule`) |
| Dependencies | None on unbuilt code. U1 data comes in through callables (`rule_for`, `catalog_has`, `loaded_subjects`), as U3 does with ports. `prereq` imports nothing outside itself (component-dependency.md) |
| Consumers | U3 (already uses `evaluate`, `Verdict`, rule types), U4 (services, ingestion), U1 (`scripts/ingest_roster.py`) |
| Not applicable | API layer, repository layer, frontend, database migrations, deployment artifacts: U2 is pure functions |

## Steps

- [x] **Step 1: `codes.py`**: course-code and clause-ID patterns, `codes_in_text` (BR-COD), `clause_slug`, `clause_key` (BR-CLA)
- [x] **Step 2: C9 `evaluator.py` and `rules.py`**: `ReviewFlag.clause_id` format; `Verdict.assumptions` and the `assumptions` argument; reasons once each; `evaluate_stored`; helpers `codes_in_rule`, `clauses_in_rule`, `simplify`, `canonical`, `logic_key`, `assign_clause_ids`, `format_rule`. The evaluation logic of Example 2 is unchanged
- [x] **Step 3: C10 `parser.py`**: `parse_pattern`, `parse_simple`, `pattern_stored_rule` (BR-PAT)
- [x] **Step 4: C11 `checks.py`**: `check_llm_parse`, `ParseCheckResult`, `CHECK_NAMES` (BR-CHK)
- [x] **Step 5: C13 `chain.py`**: `build_chain`, `PrereqChain` and node models (BR-CHN), with memoized shared prerequisites so diamond-shaped catalogs stay small
- [x] **Step 6: C14 `checklist.py`**: `build_checklist`, `Checklist`, `ChecklistItem` (BR-CKL)
- [x] **Step 7: Exports** in `prereq/__init__.py`; U3's imports unchanged
- [x] **Step 8: Test support** `tests/support/prereq_strategies.py`: domain generators (codes from the 8 core subjects plus PHYS and AEM, real clause texts, recursive rules, acyclic and cyclic catalogs) (PBT-07)
- [x] **Step 9: Example-based tests** (PBT-10) in `tests/unit/prereq/`: `test_rules.py`, `test_evaluator.py` (Example 3 cases kept), `test_parser.py`, `test_checks.py`, `test_chain.py` (including the U3 `ChainBuilder` adapter), `test_checklist.py`; every story case in business-logic-model.md section 9
- [x] **Step 10: Property tests** in `tests/property/prereq/`: P-C9-1 to P-C9-5, P-C10-1 to P-C10-5, P-C11-1 to P-C11-4, P-C12-1 to P-C12-7, P-C13-1 to P-C13-5, P-C14-1 to P-C14-5
- [x] **Step 11: Timing tests** `tests/unit/prereq/test_performance.py`: NFR-S-PERF-4, NFR-U2-1, NFR-U2-2
- [x] **Step 12: Local check**: ruff, ruff format, mypy strict (`planner`, `prereq`), full pytest with `HYPOTHESIS_PROFILE=ci` (U3 tests included, to show no regression), coverage on `prereq`, stress run of the oracle and round-trip properties
- [x] **Step 13: Code summary** `aidlc-docs/construction/u2-prereq-engine/code/code-summary.md`, including differences from component-methods.md for the contracts step and requests to other units

## Story Traceability

| Story | Code | Tests |
|---|---|---|
| US-5.1 | `evaluator`, `parser` (FR-5.6 note), `rules.evaluate_stored` | `test_evaluator`, `test_parser`; P-C12-1 to P-C12-7, P-C10-4 |
| US-5.2 | `evaluator` (clauses, unverified), `checks`, `checklist` (unverified) | `test_evaluator`, `test_checks`, `test_checklist`; P-C11-*, P-C14-4 |
| US-5.3 | `chain` | `test_chain`; P-C13-1 to P-C13-5 |
| US-1.4 | `checklist`, `evaluator` (confirmed clauses), clause IDs | `test_checklist`, `test_evaluator`; P-C14-*, P-C12-4, P-C12-5, P-C9-5 |
| US-10.1 | `parser`, `checks` | `test_parser`, `test_checks`; P-C10-*, P-C11-* |

## PBT Compliance (planning)

| Rule | Status |
|---|---|
| PBT-01 | Compliant: properties from Functional Design section 9 are Steps 10 and 11 |
| PBT-02 | Compliant: JSON round trips (P-C9-1) and format-then-parse (P-C10-1) |
| PBT-03 | Compliant: invariants P-C9-3, P-C10-2, P-C10-3, P-C12-1 to P-C12-6, P-C13-1, P-C13-2, P-C13-4, P-C14-* |
| PBT-04 | Compliant: P-C9-2, P-C9-5 |
| PBT-05 | Compliant: three-valued oracle P-C12-7; brute-force chain oracle P-C13-3 |
| PBT-06 | N/A: no stateful component in U2 |
| PBT-07 | Compliant: Step 8 generators |
| PBT-08 | Compliant: Hypothesis shrinking on; `ci` profile derandomized (shared `tests/conftest.py`) |
| PBT-09 | Compliant: Hypothesis, already selected and locked |
| PBT-10 | Compliant: Step 9 example tests, separate files from properties |
