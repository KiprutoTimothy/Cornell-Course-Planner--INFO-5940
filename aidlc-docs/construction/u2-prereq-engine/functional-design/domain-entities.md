# U2 Prerequisite Engine - Domain Entities

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U2 Prerequisite Engine (module `prereq`), owner Carey
**Plan**: `aidlc-docs/construction/plans/u2-prereq-engine-functional-design-plan.md` (Q1 to Q10, AI interpretation)
**Date**: 2026-12-16

All entities are immutable Pydantic models or plain tuples. U2 does no I/O and calls no LLM (NFR-7.1). It reads catalog data only through callables its callers pass in, so `prereq` never imports `catalog` code that is not built yet.

---

## 1. Value Types

| Type | Format | Rule |
|---|---|---|
| `CourseCode` | `^[A-Z]{2,5} \d{4}$`, for example `CS 2110` | Same pattern as U3 and the technical environment input limits |
| `ClauseId` | `^[a-z0-9]+(-[a-z0-9]+)*$`, at most 48 characters, for example `permission-of-instructor` | Unique within one course's rule; never matches the course-code pattern (U3 D9); the same clause text gives the same ID on every load (Q3:A) |
| `Subject` | the letters before the space in a course code | Used for "loaded subject" checks (Q4:A) |

## 2. C9 Rule Model

### 2.1 Rule nodes (seeded contract, unchanged shape)
| Entity | Fields | Meaning |
|---|---|---|
| `CourseReq` | `kind="course"`, `code` | The student needs this course |
| `ReviewFlag` | `kind="review"`, `reason`, `clause_id` | A clause code cannot decide ("permission of instructor", "or equivalent", "a course in linear algebra"). `reason` is the exact clause text from the catalog and is both the Needs-review reason and the checklist label |
| `AllOf` | `kind="all"`, `items` (1 or more) | Every item is needed |
| `AnyOf` | `kind="any"`, `items` (1 or more) | One item is enough |
| `Rule` | discriminated union of the four, on `kind` | Recursive |

### 2.2 `StoredRule` (unchanged)
| Field | Type | Rule |
|---|---|---|
| `course` | `CourseCode` | The course the rule belongs to |
| `kind` | `"prerequisite"` or `"corequisite"` | |
| `original_text` | text | Always shown with the verdict (FR-5.8) |
| `rule` | `Rule` or none | None: the text names nothing to check |
| `verified` | bool | False: an LLM parse failed a check (FR-5.3) |
| `method` | `"pattern"` or `"llm"` | |
| `assumptions` | tuple of text | FR-5.6 notes; empty when no default reading was needed |

### 2.3 Derived forms (new helpers in `rules.py`)
| Name | What it is |
|---|---|
| `simplify(rule)` | Same meaning, tidier shape: nested groups of the same kind flattened, single-item groups unwrapped, duplicate items removed (first one kept). Item order is kept, so checklists follow the catalog text |
| `canonical(rule)` | `simplify` plus items sorted by a fixed key. Used to compare two parses (Q5:A) |
| `clause_key(flag)` | The clause text lowercased, punctuation removed, a leading "or" and articles dropped. Two flags with the same key are the same clause |
| `assign_clause_ids(rule)` | Gives every `ReviewFlag` a `ClauseId` from its text (Q3:A) |
| `format_rule(rule)` | Readable text with full parentheses, for example `(CS 1110 or CS 1112) and MATH 1920`. Used for "Read as" notes and as the inverse of the parser in tests |
| `codes_in_rule(rule)`, `clauses_in_rule(rule)` | The codes and clauses a rule names, in text order, without duplicates |

## 3. C10 Pattern Parser

| Entity | Fields | Meaning |
|---|---|---|
| `PatternParse` | `rule: Rule`, `assumptions: tuple[str, ...]` | The result of a successful deterministic parse |

`parse_simple(text) -> Rule | None` keeps the contract. `parse_pattern(text) -> PatternParse | None` also returns the assumption note. `pattern_stored_rule(course, kind, text) -> StoredRule | None` builds the record ingestion writes (`method="pattern"`, `verified=True`).

## 4. C11 Parse Checks

| Entity | Fields | Meaning |
|---|---|---|
| `ParseCheckResult` | `verified: bool`, `failed_checks: tuple[str, ...]`, `rule: Rule` | `verified` is true exactly when `failed_checks` is empty. `rule` is the first parse, simplified, with clause IDs assigned: the rule ingestion stores |

Check names (stable strings, used in the ingestion summary): `code_format`, `codes_match_text`, `codes_in_catalog`, `keyword_flags`, `grouping`, `two_parse_agreement`.

## 5. C12 Prerequisite Evaluator

| Entity | Fields | Meaning |
|---|---|---|
| `Status` | `Met`, `Not met`, `Needs review` | Exactly three (FR-5.11) |
| `Verdict` | `status`, `missing`, `reasons`, `original_text`, `student_confirmed`, `assumptions` (new, default empty) | `missing` only for Not met; `reasons` only for Needs review; `student_confirmed` only on Met (FR-5.11); `assumptions` copied from the stored rule (FR-5.6, Q8:A) |

## 6. C13 Chain Builder

| Entity | Fields | Meaning |
|---|---|---|
| `ChainCourse` | `kind="course"`, `code`, `taken`, `on_path`, `note`, `original_text`, `requirement` | One course in the tree. `requirement` is the course's rule as a tree, or none when the walk stops here |
| `ChainClause` | `kind="clause"`, `label`, `clause_id`, `course`, `on_path` | A clause in some course's rule |
| `ChainGroup` | `kind="all"` or `"any"`, `items` | Mirrors `AllOf` and `AnyOf` |
| `ChainNote` | `none`, `no_rule`, `unverified`, `cycle`, `depth_limit`, `node_limit` | Why the walk stopped at a course, if it stopped early |
| `PrereqChain` | `target`, `root: ChainCourse`, `missing_courses: frozenset[CourseCode]`, `clauses_on_path: tuple[(course, ClauseId), ...]`, `has_cycle`, `truncated` | `missing_courses` is the marked shortest path (Q6:A). U3's `ChainBuilder` port uses only `missing_courses` |

The walk stops at a taken course, a course with no rule, an unverified rule (its codes are still shown, not counted), a cycle, the depth limit, or the node cap (Q7:A).

## 7. C14 Checklist Builder (CR-1)

| Entity | Fields | Meaning |
|---|---|---|
| `ChecklistItem` | `item_id`, `kind` (`"course"` or `"clause"`), `label`, `satisfied`, `outside_catalog`, `context` | Course items: `item_id` is the course code (U3 D9). Clause items: `item_id` is the `ClauseId`, `label` the exact clause text, `context` the codes in the same "or" group (Q10:A) |
| `Checklist` | `course`, `kind`, `original_text`, `verified`, `items`, `note` | `note` explains the unverified case (FR-5.7) |

## 8. Relationships

```mermaid
classDiagram
    class StoredRule
    class Rule
    class Verdict
    class PrereqChain
    class ChainCourse
    class Checklist
    class ChecklistItem
    class ParseCheckResult
    class PatternParse
    StoredRule "1" --> "0..1" Rule
    PatternParse "1" --> "1" Rule
    ParseCheckResult "1" --> "1" Rule
    PrereqChain "1" --> "1" ChainCourse
    ChainCourse "1" --> "0..*" ChainCourse
    Checklist "1" --> "0..*" ChecklistItem
    StoredRule ..> Verdict : evaluate
    StoredRule ..> Checklist : build_checklist
    StoredRule ..> PrereqChain : build_chain
```

**Text alternative**: A stored rule holds zero or one rule tree. The pattern parser and the parse checks each produce one rule. Evaluating a stored rule against the student's courses gives a verdict; building a checklist from it gives a checklist with any number of items; building a chain from a target course gives one root course node whose requirement tree can hold further course nodes.

## 9. What U2 Consumes and Provides

| Direction | Item | Through |
|---|---|---|
| Consumes | Stored rules per course (U1 `CatalogStore.get_rule`) | `rule_for: Callable[[CourseCode], StoredRule | None]` |
| Consumes | Course existence (U1) | `catalog_has: Callable[[CourseCode], bool]` |
| Consumes | Loaded subjects (U1 settings) | `loaded_subjects: frozenset[str]` |
| Provides to U1 ingestion | `parse_pattern`, `pattern_stored_rule`, `check_llm_parse` | Script level (`scripts/ingest_roster.py`) |
| Provides to U3 | `evaluate`, `Verdict`, `Status`, rule types; `build_chain` through the `ChainBuilder` port | Unchanged signatures |
| Provides to U4 | `evaluate_stored`, `build_chain`, `build_checklist` | Services `verdicts_for`, `prerequisite_chain`, `get_checklist` |
