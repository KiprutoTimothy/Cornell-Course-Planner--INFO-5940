# U3 Planner - Domain Entities

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U3 Planner (module `planner`), owner Timothy
**Components**: C15 Planning Models (all entities below), used by C16 to C20
**Decisions used**: `u3-planner-functional-design-plan.md` Q1 to Q11 and F1 to F4. **Change 2026-12-10**: the credit-limit table (F1:B) was removed by shared NFR Requirements Q10:C and F4:A; the student enters both credit limits

This document defines the planner's data shapes, their fields, constraints, and relationships. It is technology-agnostic in intent. The field lists refine the C15 signatures in `component-methods.md`; additions are marked **(new)**.

---

## 1. Shared Value Types

| Type | Definition | Constraint |
|---|---|---|
| `CourseCode` | Normalized course code (U1, C6) | Matches `^[A-Z]{2,5} \d{4}$` |
| `TermCode` | A fall or spring term | One of `SP27`, `FA27`, `SP28`, `FA28` inside the plan horizon. History terms from the snapshot use the same form (for example `FA23`) |
| `TermType` | `fall` or `spring` | Derived from the `FA` or `SP` prefix. Summer and winter terms are out of scope |
| `ClauseId` | ID of a non-course clause in a rule (U2, C9 `ReviewFlag.clause_id`) | Unique within one course's rule |

---

## 2. Profile Entities

### 2.1 `StudentProfile`
The student's session profile (FR-1, FR-1.7: in memory only, never written to disk).

| Field | Type | Rule |
|---|---|---|
| `student_type` | `undergraduate` or `masters` | Required |
| `program`, `college`, `year` | text | Required |
| `graduation_term` | `TermCode` | Must be `SP27` or later. Sets the end of the plan horizon (capped at `FA28`) |
| `credit_min`, `credit_max` | int | 1 ≤ min ≤ max ≤ 30. Entered by the student, who sets them to their own college or major limits (NFR Q10:C) |
| `completed`, `in_progress` | list of `CourseCode` | At most 80 codes in total. In-progress Fall 2026 courses count as completed (FR-1.3) |
| `unknown_codes` | list of text | Typed codes not in the catalog. They never satisfy a prerequisite (FR-1.2) |
| `fixed` | map `CourseCode` → `TermCode` | Pinned courses (FR-1.4). Each term must be inside the horizon, or entry fails (US-1.3) |
| `unavailable_terms` | set of `TermCode` | Blocked terms (FR-1.6) |
| `interests`, `avoid_topics` | text | At most 500 characters each |
| `skills` | list of `Skill` (U4) | The edited skill list (US-2.3) |
| `confirmed` | `ConfirmedPrerequisites` | CR-1 checklist state |

**Derived value**: `taken()` = `completed` ∪ `in_progress` ∪ `confirmed.codes_from_checklist`. It is the only set the planner treats as already done.

### 2.2 `ConfirmedPrerequisites` (CR-1)
| Field | Type | Rule |
|---|---|---|
| `clauses` | map `CourseCode` → set of `ClauseId` | A confirmed non-course clause counts for that course only (FR-1.9.4) |
| `codes_from_checklist` | set of `CourseCode` | Codes checked in any checklist. Each counts everywhere (FR-1.9.3), including codes outside the loaded catalog |

---

## 3. Plan Entities

### 3.1 `Plan`
| Field | Type | Rule |
|---|---|---|
| `terms` | ordered map `TermCode` → list of `PlannedCourse` | Keys are the horizon terms in time order, including blocked terms (shown as blocked, with no courses in a valid plan) |

A course code appears at most once in a plan.

### 3.2 `PlannedCourse`
| Field | Type | Rule |
|---|---|---|
| `code` | `CourseCode` | Must exist in the catalog |
| `credits` | int | Within the course's catalog range `[credits_min, credits_max]` |
| `credits_min`, `credits_max` **(new)** | int | Copied from the catalog so the UI can show the range and the editable field (F4:B) |
| `variable_credits` **(new)** | bool | True when `credits_min < credits_max` |
| `skills` | list of text | Mapped skills this course covers |
| `explanation` | text | Written by U4 and grounded (FR-4.5) |
| `verdict` | `Verdict` (U2) | Prerequisite verdict at this term |
| `offering` | `OfferingStatus` | Offering-term status at this term |
| `fixed` | bool | True for a pinned course (FR-1.4) |

### 3.3 `OfferingStatus` (C16)
| Field | Type | Meaning |
|---|---|---|
| `status` | `ok`, `wrong_term`, or `uncertain` | See business rule BR-OFF |
| `reason` | `none`, `not_recent`, or `no_history` **(new)** | Why it is uncertain (US-6.2 asks for the reason) |
| `term_types_seen` | set of `TermType` | Term types in the loaded history |
| `last_offered` | `TermCode` or empty | Most recent offering in the loaded history |

### 3.4 `Violation` and `ViolationKind` (C17)
| Field | Type |
|---|---|
| `kind` | `ViolationKind` |
| `course` | `CourseCode` or empty |
| `term` | `TermCode` or empty |
| `detail` | text, from a fixed template (no student free text) |

`ViolationKind` values:

| Kind | Raised when |
|---|---|
| `UNKNOWN_COURSE` | A code is not in the catalog |
| `DUPLICATE_COURSE` | A code appears more than once in the plan |
| `ALREADY_TAKEN` | A code is in `taken()` |
| `OUTSIDE_HORIZON` | A term key is outside the horizon |
| `UNAVAILABLE_TERM` | A course is in a blocked term |
| `FIXED_MISPLACED` | A pinned course is missing or not in its pinned term |
| `PREREQ_ORDER` | A prerequisite is not met by courses taken plus earlier terms |
| `COREQ_ORDER` | A corequisite is not met by courses taken plus the same or earlier terms |
| `WRONG_OFFERING_TERM` | The course was never offered in that term type |
| `OVERLAP_TAKEN` | The course is a forbidden overlap with a taken course |
| `OVERLAP_IN_PLAN` | Two planned courses are forbidden overlaps with each other |
| `CREDITS_OUT_OF_RANGE` | A course's credits are outside its catalog range |
| `CREDITS_OVER` | A term's credits are above `credit_max` |
| `CREDITS_UNDER` | A non-blocked term's credits are below `credit_min` (Q2:A) |

### 3.5 `FixResult` (C18)
| Field | Type | Rule |
|---|---|---|
| `plan` | `Plan` or empty | Present only if it passes the validator |
| `changes` | list of `PlanChangeNote` | Every move or removal, in order |
| `conflict` | `PlanConflict` or empty | Present exactly when `plan` is empty |

`PlanChangeNote` **(new)**: `code`, `action` (`moved` or `removed_duplicate`, `removed_taken`, `removed_unknown`), `from_term`, `to_term`, `reason`.

### 3.6 `PlanConflict` (C18, FR-6.6)
| Field | Type | Rule |
|---|---|---|
| `violations` | list of `Violation` | What could not be fixed by moves |
| `courses` | list of `CourseCode` | Courses involved |
| `summary` | text | Fixed template, for example "credits exceed 18 in SP28" |
| `options` | list of `RelaxOption` | What the student may relax. Never empty |

### 3.7 `RelaxOption` **(new)**
| `kind` | Offered when | Payload |
|---|---|---|
| `credit_range` | Always for `CREDITS_OVER` or `CREDITS_UNDER` | Current `credit_min`, `credit_max` |
| `number_of_courses` | Always | Movable courses the student could remove (never removed without asking, Q1:A) |
| `add_semester` | Only if an extension term exists (Q9:A) | The term that would be added |
| `move_fixed_course` | The conflict involves a pinned course (Q7:A) | The pinned course and its pinned term |

### 3.8 `PlanChange` (C20, FR-7.1)
| `action` | Fields | Rule |
|---|---|---|
| `swap` | `old_code`, `new_code` | `new_code` takes `old_code`'s term |
| `move` | `code`, `to_term` | |
| `add` | `code`, `term` | |
| `remove` | `code` | |
| `set_credits` | `code`, `credits` | Within the catalog range |
| `block_term` | `term` | Adds the term to the blocked set |

### 3.9 `ProfileChange` (C20, FR-7.3, CR-1)
| Field | Type |
|---|---|
| `field` | One of the editable profile fields, or `confirm_items`, `unconfirm_items` |
| `value` | Typed by field, validated with the same limits as profile entry |
| `course` | `CourseCode` (for `confirm_items` and `unconfirm_items` only) |

### 3.10 `EditResult` (C20)
| Field | Type | Rule |
|---|---|---|
| `plan` | `Plan` | The edited copy, not yet validated |
| `changed` | list of text | What the edit changed |
| `protected` **(new)** | set of `CourseCode` | Courses the student just edited. The Fixer treats them as fixed for this repair (Q10:A) |

---

## 4. Recommendation Entities (C19)

### 4.1 `Recommendation`
| Field | Type | Rule |
|---|---|---|
| `code`, `title`, `credits_min`, `credits_max`, `roster_url` | from the catalog | |
| `skills_covered` | list of text | Every mapped skill whose search hits contain this course. Never empty (US-4.1) |
| `new_skills` **(new)** | list of text | `skills_covered` minus skills already covered by taken courses (F2:A) |
| `missing_prereqs` | int | Courses in U2's chain that are not taken |
| `verdict` | `Verdict` (U2) | Against `taken()` now |
| `avoided_topic` **(new)** | text or empty | The avoided topic it matched, if any (F3:A) |
| `placeable` **(new)** | bool | False when a higher-ranked candidate is a forbidden overlap (Q11:A) |
| `overlaps_with` **(new)** | `CourseCode` or empty | The higher-ranked course that blocked it |
| `rank` | int | 1 = best |

### 4.2 `RankResult` **(new)**
`rank_candidates` returns `recommendations` (list of `Recommendation`, in rank order) and `avoid_applied` (bool). `avoid_applied` is false when the similarity check failed, so the UI can say "topics to avoid not applied" (BR-ERR-4).

### 4.3 `AvoidTopic` **(new)**
A trimmed, non-empty piece of `avoid_topics` after splitting on commas and semicolons. At most 10 topics, each at most 100 characters.

---

## 5. Relationships

```mermaid
classDiagram
    StudentProfile "1" --> "1" ConfirmedPrerequisites
    StudentProfile "1" --> "0..*" Skill
    Plan "1" --> "1..4" Term
    Term "1" --> "0..*" PlannedCourse
    PlannedCourse "1" --> "1" Verdict
    PlannedCourse "1" --> "1" OfferingStatus
    FixResult "1" --> "0..1" Plan
    FixResult "1" --> "0..1" PlanConflict
    PlanConflict "1" --> "1..*" Violation
    PlanConflict "1" --> "1..*" RelaxOption
    EditResult "1" --> "1" Plan
    Recommendation "1" --> "1" Verdict
```

**Text alternative**: A student profile has one set of confirmed prerequisites and any number of skills. A plan has one to four terms; each term has any number of planned courses; each planned course has one verdict (from U2) and one offering status. A fix result holds either a valid plan or a conflict; a conflict holds one or more violations and one or more relax options. An edit result holds the edited plan. A recommendation holds one verdict.

### Dependencies on other units
| From | Used by U3 | Note |
|---|---|---|
| U1 `CatalogStore` | `has_course`, `get_course(s)` (credits range, title), `offering_terms`, `get_rule`, `forbidden_overlaps` | Existing signatures |
| U1 `CatalogStore.similarity(text, code) -> float` | Avoided-topic match (F3:A) | **New interface request for U1 (Addis)**: cosine similarity between the embedding of `text` and the course's title-plus-description embedding |
| U1 latest snapshot term | Recent-offering window (BR-OFF-2) | Derived from `offering_terms` over the catalog, or exposed by U1 as `latest_term()` (request to Addis) |
| U2 `evaluate`, `Verdict`, `Status` | Validator and ranker | |
| U2 `build_chain` | Ranker (`missing_prereqs`) | |
| U1 `SearchHit` (C7), U4 `Skill` | Ranker input | Types only |
