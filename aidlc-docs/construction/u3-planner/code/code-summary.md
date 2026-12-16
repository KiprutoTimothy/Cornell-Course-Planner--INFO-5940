# U3 Planner - Code Summary

**Stage**: CONSTRUCTION - Code Generation (Part 2)
**Unit**: U3 Planner, owner Timothy
**Plan**: `aidlc-docs/construction/plans/u3-planner-code-generation-plan.md` (Question 1:A)
**Date**: 2026-12-11

---

## 1. Files Created

### Project skeleton (Step 1, shared)
| File | Purpose |
|---|---|
| `pyproject.toml` | uv project `course-planner`, Python 3.12; runtime `pydantic`; dev `pytest`, `hypothesis`, `pytest-cov`, `ruff`, `mypy`; ruff, mypy (strict for `planner` and `prereq`), and pytest settings (`-m 'not llm'`) |
| `uv.lock` | Locked dependencies |
| `.gitignore` | Added Python caches, `.venv/`, `data/index/`, `logs/`, `scratch/` |
| `src/course_planner/__init__.py` | Package root |
| `tests/conftest.py` | Hypothesis profiles `ci` (200, derandomized) and `dev` (50) |

### U2 contract seed (Step 2; owner Carey from now on)
| File | Purpose |
|---|---|
| `src/course_planner/prereq/evaluator.py` | Example 2 from `docs/technical-environment.md`, unchanged (C9 rule model, C12 evaluator) |
| `src/course_planner/prereq/rules.py` | `StoredRule`, `RuleKind` (types only, C9) |
| `src/course_planner/prereq/__init__.py` | Exports |

### U3 source (`src/course_planner/planner/`)
| File | Component | Content |
|---|---|---|
| `ports.py` | — | `CatalogReader`, `CourseInfo`, `SearchHit` Protocols; `ChainBuilder` type |
| `errors.py` | — | `PlannerInputError` with fixed-template public messages |
| `models.py` | C15 | All entities; horizon and term helpers (`HORIZON`, `plan_terms`, `term_key`, `term_type`) |
| `terms.py` | C16 | `placeable_terms`, `extension_term`, `recent_window`, `offering_status`, `term_credits`, `overlaps` |
| `validator.py` | C17 | `validate_plan`, `annotate_plan`, shared rule helpers |
| `fixer.py` | C18 | `fix_plan` |
| `ranker.py` | C19 | `rank_candidates`, `avoid_topics` |
| `editor.py` | C20 | `apply_plan_change`, `apply_profile_change` |
| `__init__.py` | — | Public API (35 names) |

### Tests
| File | Content |
|---|---|
| `tests/support/fixture_catalog.py` | In-memory `CatalogReader` with 18 courses covering every story case; `reference_chain` on the real evaluator |
| `tests/support/strategies.py` | Builders; generators `profiles`, `profile_and_plan`, `valid_plans`, `perturbed_plans` |
| `tests/unit/planner/test_models.py`, `test_terms.py`, `test_validator.py`, `test_fixer.py`, `test_ranker.py`, `test_editor.py` | Example-based tests, including the acceptance criteria of US-1.3, US-4.1, US-6.1, US-6.2, US-6.3 |
| `tests/unit/planner/test_performance.py` | NFR-S-PERF-2 and NFR-S-PERF-3 timing tests |
| `tests/property/planner/test_models_terms_properties.py` | P-C15-1, P-C15-2, P-C16-1 to P-C16-5 |
| `tests/property/planner/test_validator_fixer_properties.py` | P-C17-1 to P-C17-5, P-C18-1 to P-C18-6 |
| `tests/property/planner/test_ranker_editor_properties.py` | P-C19-1 to P-C19-4, P-C20-1 to P-C20-5 (stateful) |

---

## 2. Public API

`StudentProfile`, `ConfirmedPrerequisites`, `Plan`, `PlannedCourse`, `OfferingStatus`, `Violation`, `ViolationKind`, `FixResult`, `PlanConflict`, `RelaxOption`, `PlanChangeNote`, `PlanChange`, `ProfileChange`, `EditResult`, `Recommendation`, `RankResult`, `PlannerInputError`; `validate_plan`, `annotate_plan`, `fix_plan`, `rank_candidates`, `apply_plan_change`, `apply_profile_change`, `plan_terms`, `placeable_terms`, `extension_term`, `offering_status`, `term_credits`, `overlaps`, `avoid_topics`; ports `CatalogReader`, `CourseInfo`, `SearchHit`, `ChainBuilder`.

---

## 3. Differences From the Design (for the contracts step and U4/U5)

| # | Change | Reason |
|---|---|---|
| D1 | `EditResult` also returns the edited `profile` | Pins (`fixed`) and blocked terms live in the profile; `move`, `remove`, `swap`, and `block_term` change them (BR-EDT-5, BR-EDT-6) |
| D2 | `apply_plan_change(plan, change, profile, catalog)` takes the catalog | Needed for BR-EDT-3 (code exists) and BR-CRD-6 (credit range) |
| D3 | `plan_terms(graduation_term)` has no `unavailable` argument | Blocked terms stay in the horizon (BR-HOR-2); `placeable_terms(profile)` removes them |
| D4 | `PlannedCourse.verdict` and `.offering` are optional | Agent proposals do not carry them; `annotate_plan` fills them for display |
| D5 | `StudentProfile.skills` is a list of skill names (`str`) | Keeps `planner` free of U4 types; U4 maps its `Skill` objects to names |
| D6 | `PlanChangeNote.action` adds `placed_fixed` and `credits_adjusted`; `PlanConflict` adds `unplaced` | A pinned course missing from a proposal is placed; credits outside the catalog range are brought into range; courses the Fixer cannot place are listed, never dropped (Q1:A) |
| D7 | The Fixer makes up to two placement attempts: nearest term first (BR-FIX-5), then, only if that fails, courses other courses need are placed as early as possible | A brute-force check found 25 of 300 damaged plans where attempt 1 alone gave a conflict although moves could fix them; with attempt 2 the count is 0. Property P-C18-6 (oracle) now guards this |
| D8 | `rank_candidates(..., chain_builder, avoid_threshold)` | The threshold comes from settings through U4, so `planner` never reads settings |
| D9 | Checklist items in `ProfileChange.items`: a course code is a course item; anything else is a clause ID | C14's item ID format is not defined yet; U2 should keep clause IDs from matching the course-code pattern |

None of these change a business rule. D1 to D9 should be reviewed in the contracts step (Revanth, Carey).

---

## 4. Swap-in Steps When Other Units Land

1. **U1 `CatalogStore`**: must provide `similarity(text, code)` and `latest_term()` (requested), plus the existing methods; nothing to change in U3. Replace `tests/support/fixture_catalog.py` with U1's fixture catalog where it covers the same cases, or keep it as a U3-only fixture.
2. **U2 `build_chain`**: U4 passes `lambda code, taken: build_chain(code, taken, rule_for).missing_courses` (or similar) as `chain_builder`.
3. **U2 evaluator**: Carey owns `prereq/evaluator.py` and `prereq/rules.py`; any signature change goes through the workflow and the U3 tests show the impact.

---

## 5. Story and Rule Traceability

| Story | Code | Tests |
|---|---|---|
| US-1.3 | `models.StudentProfile` (pins, blocked terms), `validator`, `fixer`, `ranker` (avoid topics) | `test_models` pin errors; `test_validator` blocked and pinned; `test_fixer` pinned; `test_ranker` avoided topic |
| US-4.1 | `ranker` | `test_ranker` skills, reachability, exclusions; P-C19-1 to 4 |
| US-6.1 | `terms`, `validator`, `fixer` | `test_validator`, `test_fixer`; P-C17-*, P-C18-*; timing tests |
| US-6.2 | `terms.offering_status`, `validator` | `test_terms`, `test_validator` offering cases; P-C16-3 |
| US-6.3 | `fixer._conflict`, `terms.extension_term` | `test_fixer` conflict cases; P-C18-5 |
| US-1.4, US-7.1, US-7.3 | `editor`, `models.ConfirmedPrerequisites`, `validator` (confirmed clauses) | `test_editor`, `test_validator` confirmed clause; P-C20-* |

---

## 6. Local Check Results (Step 16, 2026-12-11)

| Check | Result |
|---|---|
| `ruff check src tests` | Pass |
| `ruff format --check src tests` | Pass (32 files) |
| `mypy src/course_planner/planner src/course_planner/prereq` (strict) | Pass, no issues in 12 files |
| `pytest` with `HYPOTHESIS_PROFILE=ci` | **132 passed** |
| Coverage, `planner` and `prereq` | **98.2%** (gate 90%) |
| Timing: validate + fix | about 0.01 s (limit 1 s) |
| Timing: rank 200 candidates | about 0.03 s (limit 2 s) |
| Stress: 3,000 examples each for P-C18-1, P-C18-3, P-C18-4, P-C18-6 | Pass (section 7) |

Full CI (GitHub Actions workflow, `pip-audit`) is set up in Build and Test.

## 7. Stress Run

Run 2026-12-11 after change D7, 3,000 random examples each, no example database: **all passed** for P-C18-6 (oracle: the Fixer finds a plan whenever moves alone can), P-C18-4 (fixing twice changes nothing), P-C18-3 (nothing chosen is dropped), and P-C18-1 (plan passes the validator, or conflict).
