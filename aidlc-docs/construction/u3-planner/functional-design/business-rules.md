# U3 Planner - Business Rules

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U3 Planner (module `planner`), owner Timothy
**Decisions used**: `u3-planner-functional-design-plan.md` Q1 to Q11 and F1 to F4. **Change 2026-12-10**: the credit-limit table (F1:B) was removed by shared NFR Requirements Q10:C and F4:A; the student enters both credit limits
**Entities**: see `domain-entities.md`

Each rule has an ID used by `business-logic-model.md` and the tests.

---

## BR-HOR: Plan Horizon (C16, FR-6.1, FR-1.6)

| ID | Rule | Source |
|---|---|---|
| BR-HOR-1 | Horizon terms are `SP27`, `FA27`, `SP28`, `FA28`, in that order, ending at the earlier of `graduation_term` and `FA28` | FR-6.1 |
| BR-HOR-2 | Blocked terms stay in the plan as blocked and get no courses | FR-1.6, US-1.3 |
| BR-HOR-3 | Placeable terms = horizon terms minus blocked terms. If there are no placeable terms, planning returns a conflict with `add_semester` (if possible) and `credit_range` options, never an empty "valid" plan | FR-6.6 |
| BR-HOR-4 | A `graduation_term` before `SP27` is rejected at profile entry with a text error | NFR-4.3 |
| BR-HOR-5 | **Extension term** (Q9:A): the first term after the horizon's last term, up to `FA28`, that is not blocked. "Add a semester" is offered only if an extension term exists, so a plan already at 4 terms never gets it | FR-6.6, US-6.3 |

## BR-PIN: Fixed (Pinned) Courses (FR-1.4, FR-6.2, Q7:A)

| ID | Rule |
|---|---|
| BR-PIN-1 | A pin to a term outside the horizon is rejected at profile entry with a text error naming the allowed terms (US-1.3) |
| BR-PIN-2 | A pinned course is placed first, in its pinned term, and its credits count toward that term |
| BR-PIN-3 | The Fixer never moves or removes a pinned course |
| BR-PIN-4 | If a pinned course breaks a rule (prerequisite order, offering term, blocked term, credit limit), the result is a `PlanConflict` that names it and offers `move_fixed_course`. The student decides (Q7:A) |
| BR-PIN-5 | An explicit chat edit by the student (`move`, `remove`) may change or remove a pin, because the student has the final say (Q10:A) |

## BR-CRD: Credits (C16, FR-6.5, Q2:A, F4:B, NFR Q10:C)

| ID | Rule |
|---|---|
| BR-CRD-1 | `credit_min` and `credit_max` are integers with 1 ≤ min ≤ max ≤ 30 |
| BR-CRD-2 | The student enters both the minimum and the maximum, set to their own college or major limits. The app does not prefill them (NFR Q10:C, F4:A) |
| BR-CRD-3 | Every non-blocked term must have total credits ≥ `credit_min` (`CREDITS_UNDER`) and ≤ `credit_max` (`CREDITS_OVER`). Below the minimum the student would not be full-time (Q2:A) |
| BR-CRD-4 | A term's total is the sum of its courses' `credits`, pinned courses included |
| BR-CRD-5 | A planned course's `credits` default to the catalog **minimum** (F4:B). Courses with variable credits are marked so the UI shows the range and an editable credits field |
| BR-CRD-6 | A `set_credits` edit must stay within the course's catalog range, or the edit is rejected with a text error |

## BR-OFF: Offering Terms (C16, FR-6.4, Q4:A)

| ID | Rule |
|---|---|
| BR-OFF-1 | Term types seen = the fall or spring types in the course's loaded offering history |
| BR-OFF-2 | **Recent window** = the 4 most recent fall and spring terms in the loaded snapshot (2 years) |
| BR-OFF-3 | For a course in term T of type t: if the history is empty → `uncertain`, reason `no_history`, any term type allowed. Otherwise, if t is not among the term types seen → `wrong_term` (a violation). Otherwise, if no offering of type t falls in the recent window → `uncertain`, reason `not_recent`. Otherwise → `ok` |
| BR-OFF-4 | `uncertain` is never a violation. It always shows a text warning that says why ("not offered since FA22" or "no offering history: check with the department or instructor") (US-6.2, Q4 answer) |

## BR-PRQ: Prerequisites and Corequisites (C17, FR-6.5, FR-5.11, Q3:A)

| ID | Rule |
|---|---|
| BR-PRQ-1 | For course c in term T: **taken-before** = `taken()` ∪ codes in plan terms before T. The prerequisite verdict is `evaluate(rule, taken-before, text, verified, confirmed.clauses[c])` |
| BR-PRQ-2 | **Met** (including Met, student-confirmed) → no violation |
| BR-PRQ-3 | **Not met** → `PREREQ_ORDER`, listing the missing codes. Placing the missing courses in earlier terms turns the verdict to Met |
| BR-PRQ-4 | **Needs review** (including unverified parse) → allowed and shown with the verdict. Order is still enforced for the codes the rule names: if a named code is in the plan in term T or later → `PREREQ_ORDER` |
| BR-PRQ-5 | Corequisites use **taken-through** = `taken()` ∪ codes in terms up to and including T. Not met → `COREQ_ORDER` |
| BR-PRQ-6 | A course with no stored rule has no prerequisite violation |
| BR-PRQ-7 | The planner never changes a verdict's status. It only chooses which taken set to evaluate against (U2 owns evaluation) |

## BR-OVL: Forbidden Overlaps (FR-4.4, FR-5.10, Q11:A)

| ID | Rule |
|---|---|
| BR-OVL-1 | Two courses overlap if either lists the other in `forbidden_overlaps` (symmetric) |
| BR-OVL-2 | The ranker excludes candidates that overlap a taken course |
| BR-OVL-3 | When two candidates overlap each other, only the higher-ranked one is placeable; the other stays in the list with `placeable = false` and `overlaps_with` set (Q11:A) |
| BR-OVL-4 | The validator still checks `OVERLAP_TAKEN` and `OVERLAP_IN_PLAN` on every plan (defense in depth against LLM proposals) |

## BR-VAL: Validator (C17, FR-6.5, FR-6.7)

| ID | Rule |
|---|---|
| BR-VAL-1 | `validate_plan` returns every violation of BR-HOR, BR-PIN, BR-CRD, BR-OFF, BR-PRQ, and BR-OVL, plus `UNKNOWN_COURSE`, `DUPLICATE_COURSE`, and `ALREADY_TAKEN` |
| BR-VAL-2 | An empty list means the plan is valid. No plan is shown unless the list is empty (FR-6.7) |
| BR-VAL-3 | The validator is pure: same inputs, same output, in a fixed order (term order, then course order, then kind) |
| BR-VAL-4 | Violation details use fixed templates with codes, terms, and numbers only. No student free text (NFR-4.2) |

## BR-FIX: Fixer (C18, FR-6.3, FR-6.6, Q1:A, Q7:A, Q10:A)

| ID | Rule |
|---|---|
| BR-FIX-1 | The Fixer **moves** courses. It never drops a course the student or the planner chose (Q1:A, US-6.3) |
| BR-FIX-2 | Exception, because nothing chosen is lost: it removes a second copy of a duplicate code, a code already taken, and a code not in the catalog. Each removal is listed in `changes` |
| BR-FIX-3 | Pinned courses and courses in `EditResult.protected` are **immovable** |
| BR-FIX-4 | The result is either a plan that passes the validator or a `PlanConflict`, never an invalid plan (FR-6.7) |
| BR-FIX-5 | Each course keeps its current term when that term still works. The Fixer moves only courses that are in a violation or that must make room for one (FR-7.4) |
| BR-FIX-6 | A valid input plan is returned unchanged, with no changes listed |
| BR-FIX-7 | Same inputs, same output (deterministic tie-breaks: ranking order, then course code) |
| BR-FIX-9 | *Added 2026-12-17 (Build and Test, live run):* (a) Filling a term under the credit minimum keeps a move when it lowers the violation count, or keeps the count and lowers the total credit shortfall, and adds no non-credit violation; counting violations alone rejected every partial fill. (b) If attempts 1 and 2 fail, attempt 3 places courses offered in one kind of term (fall or spring) before courses offered in both, so flexible courses do not take the only terms the others can use. Attempts 1 and 2 are unchanged |
| BR-FIX-8 | A conflict always lists at least one relax option. The options follow `domain-entities.md` 3.7 |

## BR-RNK: Ranking (C19, FR-4.3, FR-4.4, Q5:A, Q6:C, F2:A, F3:A)

| ID | Rule |
|---|---|
| BR-RNK-1 | Candidates = every code in any skill's search hits, minus `taken()`, minus codes not in the catalog, minus overlaps with taken courses |
| BR-RNK-2 | `skills_covered(c)` = mapped skills whose hits contain c. **Already covered** = skills whose hits contain at least one taken course. `new_skills(c)` = `skills_covered(c)` minus already covered (F2:A) |
| BR-RNK-3 | `missing_prereqs(c)` = number of distinct courses in U2's `build_chain(c, taken())` that are not taken. Review clauses count 0 |
| BR-RNK-4 | **Avoided** (F3:A): split `avoid_topics` on commas and semicolons into at most 10 trimmed topics; c is avoided if `similarity(topic, c)` ≥ `avoid_similarity_threshold` for any topic. The threshold is configuration, default 0.7 |
| BR-RNK-5 | Sort key, in order: (1) number of new skills, high first; (2) not avoided before avoided; (3) missing prerequisites, low first; (4) course code, A to Z. So an avoided course ranks below every non-avoided course with the same number of new skills (Q5:A) |
| BR-RNK-6 | Every recommendation lists at least one covered skill (US-4.1) |
| BR-RNK-7 | After sorting, apply BR-OVL-3 from the top of the list down |
| BR-RNK-8 | The ranker is deterministic: the same hits, profile, and catalog give the same list |

## BR-EDT: Plan and Profile Edits (C20, FR-7.1, FR-7.3, FR-7.4, FR-1.9)

| ID | Rule |
|---|---|
| BR-EDT-1 | An edit applies to a copy; the current plan is kept until the edited plan passes the validator (directly or after the Fixer) |
| BR-EDT-2 | Only the courses the change names are touched; every other course keeps its term and credits |
| BR-EDT-3 | Codes in a change must be in the catalog. `add` and `swap` reject a code that is already planned or taken |
| BR-EDT-4 | The courses the change names go into `protected` (Q10:A). If the plan cannot pass without moving them, the edit is reported as not possible and the old plan is kept |
| BR-EDT-5 | `block_term` adds the term to the blocked set. The courses in it are left in place for the validator to flag; the Fixer then moves non-pinned ones, and pinned ones become a conflict (BR-PIN-4) |
| BR-EDT-6 | `move` or `remove` of a pinned course updates or clears the pin (BR-PIN-5) |
| BR-EDT-7 | `confirm_items`: a course item adds the code to `codes_from_checklist` (FR-1.9.3); a clause item adds the clause ID to `clauses[course]` only (FR-1.9.4). `unconfirm_items` removes them. Confirming twice is the same as once |
| BR-EDT-8 | Profile changes go through the same limits as profile entry (BR-CRD-1, input limits in `docs/technical-environment.md`) and return a new profile; the old one is not modified |
| BR-EDT-9 | After a profile change, placements are re-checked incrementally: validate the current plan with the new profile, then fix if needed (FR-1.9.8, FR-7.4) |

## BR-ERR: Errors and Inputs

| ID | Rule |
|---|---|
| BR-ERR-1 | Invalid input (bad code, term outside the horizon, credits out of range, too-long text) raises a typed error with a public message from a fixed template (SECURITY-05, SECURITY-15) |
| BR-ERR-2 | The planner never logs profile content; it logs only counts, kinds, and timings (NFR-4.2) |
| BR-ERR-3 | A missing course rule or offering history is not an error; it follows BR-PRQ-6 and BR-OFF-3 |
| BR-ERR-4 | If `similarity` (U1) fails, the ranker logs the error kind and ranks with no avoided courses, marking the list "topics to avoid not applied". It does not fail the request (fail-safe, RESILIENCY-10) |
