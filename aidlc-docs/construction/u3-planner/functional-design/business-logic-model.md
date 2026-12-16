# U3 Planner - Business Logic Model

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U3 Planner (module `planner`), owner Timothy
**Rules**: `business-rules.md` (IDs such as BR-FIX-1). **Entities**: `domain-entities.md`
**Decisions used**: `u3-planner-functional-design-plan.md` Q1 to Q11 and F1 to F4. **Change 2026-12-10**: the credit-limit table (F1:B) was removed by shared NFR Requirements Q10:C and F4:A; the student enters both credit limits

All U3 logic is deterministic and needs no model (NFR-7.1). The LLM only proposes placements and edits (U4); U3 decides whether they are valid and repairs them.

---

## 1. Interface Refinements

These refine the C16 to C20 signatures in `component-methods.md`. The contracts step (Revanth, reviewed by all) should adopt them.

| Function | Change | Reason |
|---|---|---|
| `fix_plan(plan, violations, profile, catalog, protected=frozenset(), rank_order=())` | Adds `protected` and `rank_order` | Q10:A (just-edited courses are immovable); deterministic tie-breaks (BR-FIX-7) |
| `apply_plan_change(...) -> EditResult` | `EditResult` adds `protected` | Q10:A |
| `rank_candidates(...) -> RankResult` | Returns `RankResult` instead of a bare list | BR-ERR-4 |
| `offering_status(code, term, history, latest_term) -> OfferingStatus` | Adds `latest_term` | Recent window (BR-OFF-2) |
| `placeable_terms(profile) -> list[TermCode]`, `extension_term(profile) -> TermCode or None` | New in C16 | BR-HOR-3, BR-HOR-5 |
| U1: `CatalogStore.similarity(text, code) -> float` | **New request to U1 (Addis)** | F3:A |

---

## 2. C16 Offering and Credit Rules

### `plan_terms(graduation_term, unavailable)`
1. Take `[SP27, FA27, SP28, FA28]`.
2. Keep the terms up to and including the earlier of `graduation_term` and `FA28` (BR-HOR-1).
3. Return them in order. Blocked terms stay in the list; `placeable_terms` removes them (BR-HOR-2, BR-HOR-3).

### `extension_term(profile)`
Return the first term after the horizon's last term, up to `FA28`, that is not blocked; otherwise none (BR-HOR-5).

### `offering_status(code, term, history, latest_term)`
1. `seen` = term types in `history`.
2. `window` = the 4 fall and spring terms ending at `latest_term`.
3. No history → `uncertain`, `no_history`.
4. Type of `term` not in `seen` → `wrong_term`.
5. No offering of that type in `window` → `uncertain`, `not_recent`.
6. Otherwise `ok` (BR-OFF-3).

### `term_credits(courses)`
Sum of `credits` (BR-CRD-4).

### `overlaps(codes, taken, overlap_of)`
Return each pair (a, b), with a < b, where a and b are both in `codes` or one is in `taken`, and either lists the other (BR-OVL-1). Pairs are sorted.

---

## 3. C17 Plan Validator: `validate_plan(plan, profile, catalog)`

Go through the plan once, in term order, keeping a running set **before** = `taken()` plus the codes of earlier terms.

```
violations = []
check term keys against plan_terms(profile)          -> OUTSIDE_HORIZON
check pinned courses are in their pinned terms         -> FIXED_MISPLACED
seen = {}
for term in plan terms, in order:
    through = before + codes in this term
    for course in term, in order:
        not in catalog               -> UNKNOWN_COURSE (skip remaining checks for it)
        already in seen              -> DUPLICATE_COURSE
        in taken()                   -> ALREADY_TAKEN
        term is blocked              -> UNAVAILABLE_TERM
        credits outside catalog range-> CREDITS_OUT_OF_RANGE
        offering_status == wrong_term-> WRONG_OFFERING_TERM
        prerequisite verdict vs before (BR-PRQ-1 to 4) -> PREREQ_ORDER
        corequisite verdict vs through (BR-PRQ-5)      -> COREQ_ORDER
        overlap with taken()         -> OVERLAP_TAKEN
    overlaps inside the plan so far  -> OVERLAP_IN_PLAN
    if term not blocked: credits > max -> CREDITS_OVER; credits < min -> CREDITS_UNDER
    before = through
return violations in a fixed order (BR-VAL-3)
```

The validator also fills each `PlannedCourse.verdict` and `.offering` for display (on a copy). It never changes placements.

---

## 4. C18 Plan Fixer: `fix_plan(...)`

```mermaid
flowchart TD
    A["Input plan and violations"] --> B{"Any violations?"}
    B -->|"no"| R1["Return plan unchanged"]
    B -->|"yes"| C["Clean up: remove duplicates, taken, unknown codes"]
    C --> D["Keep immovable courses in place: pinned and protected"]
    D --> E["Re-place movable courses in dependency order, current term first"]
    E --> F["Fill terms under the credit minimum by moving courses"]
    F --> G{"Validator passes?"}
    G -->|"yes"| R2["Return fixed plan and list of changes"]
    G -->|"no"| H["Build PlanConflict with relax options"]
    H --> R3["Return conflict, no plan"]
```

**Text alternative**: If there are no violations, the plan is returned unchanged. Otherwise the Fixer removes duplicate, already-taken, and unknown codes; keeps pinned and protected courses in place; re-places the movable courses in dependency order, trying each course's current term first; then moves courses into terms under the credit minimum. If the validator then passes, it returns the fixed plan and the list of changes. If not, it returns a conflict with relax options and no plan.

### Steps
1. **No violations** → return the plan unchanged, with no changes (BR-FIX-6).
2. **Clean up** (BR-FIX-2): remove second copies of a code, codes in `taken()`, and codes not in the catalog. Record each removal.
3. **Immovable set** `M` = pinned courses ∪ `protected` (BR-FIX-3). Start the working plan `S` with only `M` in their terms.
4. **Order the movable courses** `R`: a course goes after any course its rule names (dependency order within the plan). Ties: current term, then `rank_order`, then course code.
5. **Place each course in `R`**. Candidate terms = placeable terms, ordered by distance from the course's current term (current first; on a tie, the earlier term first). Take the first term where all of these hold against `S`:
   - offering status is not `wrong_term`
   - the prerequisite verdict against courses taken plus earlier terms is not Not met, and no named code sits in the same or a later term
   - it comes before any immovable course whose rule names it
   - the term's credits plus this course stay ≤ `credit_max`
   - no forbidden overlap with `S` or `taken()`

   Add it to `S` and record a move if the term changed. If no term works, add it to **unplaced** (it is not dropped).
6. **Fill short terms** (BR-CRD-3): for each placeable term under `credit_min`, in order, try moving one movable course from the nearest term that would stay at or above the minimum. Keep the move only if the total violation count goes down. Stop after at most (courses × terms) attempts, which guarantees the loop ends.
7. **Final check**: run `validate_plan` on `S`.
   - No violations and nothing unplaced → return `FixResult(plan=S, changes)`.
   - Otherwise → return `FixResult(plan=None, conflict)`. The conflict lists the remaining violations, the unplaced courses, and the relax options (step 8). No plan is returned (BR-FIX-4).
8. **Relax options** (BR-FIX-8, `domain-entities.md` 3.7):
   - `credit_range` if any `CREDITS_OVER`, `CREDITS_UNDER`, or unplaced course
   - `number_of_courses`, always, listing the movable courses involved
   - `add_semester` only if `extension_term(profile)` exists (Q9:A)
   - `move_fixed_course` if a violation names a pinned course (Q7:A)

Because step 7 always runs the validator, the Fixer can never return an invalid plan (NFR-7.2 invariant).

---

## 5. C19 Recommendation Ranker: `rank_candidates(hits_by_skill, profile, catalog)`

1. `taken` = `profile.taken()`.
2. **Candidates** (BR-RNK-1): every code in any skill's hits, minus taken, minus codes not in the catalog, minus overlaps with taken courses.
3. **Already-covered skills** = skills whose hits include a taken course (F2:A).
4. For each candidate c:
   - `skills_covered` = skills whose hits include c
   - `new_skills` = `skills_covered` minus already-covered skills
   - `missing_prereqs` = courses in `build_chain(c, taken, catalog rule)` not in taken
   - `verdict` = `evaluate` against taken, with `confirmed.clauses[c]`
   - `avoided_topic` = the first topic with `similarity(topic, c)` ≥ threshold, or none (F3:A). If `similarity` raises, set `avoid_applied = false` and skip this step for all candidates (BR-ERR-4)
5. **Sort** by (−len(`new_skills`), avoided, `missing_prereqs`, code) (BR-RNK-5).
6. **Overlap pass** (Q11:A): from the top down, if a candidate overlaps an earlier placeable candidate, set `placeable = false` and `overlaps_with`.
7. Number the ranks from 1 and return `RankResult`.

Only placeable recommendations go to U4's placement proposal.

---

## 6. C20 Plan Editor

### `apply_plan_change(plan, change, profile)`
1. Validate the change's inputs (BR-EDT-3, BR-CRD-6). An invalid change raises a typed error with a public message.
2. Copy the plan.
3. Apply the action:

| Action | Effect on the copy | `protected` |
|---|---|---|
| `swap(old, new)` | Replace `old` with `new` in the same term; `new` gets its catalog minimum credits | `{new}` |
| `move(code, to_term)` | Move it; if pinned, update the pin | `{code}` |
| `add(code, term)` | Add with catalog minimum credits | `{code}` |
| `remove(code)` | Remove it; if pinned, clear the pin | `{}` |
| `set_credits(code, n)` | Change its credits | `{code}` |
| `block_term(term)` | Add the term to the blocked set; leave its courses for the validator | `{}` |

4. Return `EditResult(plan=copy, changed, protected)`. Every course not named keeps its term and credits (BR-EDT-2).

### `apply_profile_change(profile, change)`
1. Validate the value with the profile-entry limits (BR-EDT-8).
2. Return a new profile with the field changed. `confirm_items` and `unconfirm_items` follow BR-EDT-7.

---

## 7. Place in the Service Flows (`services.md`)

| Flow | U3 steps |
|---|---|
| **1. First plan** | `rank_candidates` → U4 proposes a placement from placeable recommendations, pinned courses first, at catalog minimum credits → `validate_plan` → U4 retries with the violations (fixed number of times) → `fix_plan` → valid plan, or conflict to the student (FR-6.6). `resolve_conflict` applies the chosen relaxation and re-enters at the proposal |
| **2. Chat edit** | U4 turns the message into a `PlanChange` → `apply_plan_change` → `validate_plan` → if needed, `fix_plan` with `protected` → valid plan replaces the old one; a conflict is explained and the old plan is kept (BR-EDT-4) |
| **3. Profile or checklist change** | `apply_profile_change` → `validate_plan` on the current plan → if needed, `fix_plan` → valid plan, or conflict (FR-1.9.8). Not part of the first-plan time |

---

## 8. Testable Properties (PBT-01)

Generators (PBT-07) draw codes from the U1 fixture catalog, terms from the horizon, credits from each course's range, and prerequisite rules as random acyclic graphs over fixture codes. Seeds are recorded and failing cases shrink to a minimal plan (PBT-08).

| ID | Component | Property | Category |
|---|---|---|---|
| P-C15-1 | C15 | `StudentProfile`, `Plan`, `PlanChange`, `ProfileChange`, and `FixResult` serialize and parse back to equal values | Round-trip |
| P-C15-2 | C15 | `taken()` contains `completed`, `in_progress`, and every `codes_from_checklist` code | Invariant |
| P-C16-1 | C16 | `plan_terms` gives 1 to 4 terms, in time order, all from `SP27` to `FA28`, none after the graduation term | Invariant |
| P-C16-2 | C16 | `term_credits` does not depend on course order, and `term_credits(A + B) = term_credits(A) + term_credits(B)` | Commutativity, Induction |
| P-C16-3 | C16 | `offering_status` agrees with a direct reference implementation of BR-OFF-3 | Oracle |
| P-C16-4 | C16 | `overlaps` is symmetric: swapping the roles of a and b gives the same pairs | Commutativity |
| P-C16-5 | C16 | `extension_term` exists only if the plan has fewer than 4 terms | Invariant |
| P-C17-1 | C17 | A plan built by a simple valid-plan generator has no violations | Oracle |
| P-C17-2 | C17 | Moving a course into a term at or before one of its required prerequisites gives `PREREQ_ORDER` | Invariant (metamorphic) |
| P-C17-3 | C17 | Raising a term's credits above `credit_max` gives `CREDITS_OVER`; lowering below `credit_min` gives `CREDITS_UNDER` | Invariant (metamorphic) |
| P-C17-4 | C17 | Reordering courses inside a term gives the same set of violations | Commutativity |
| P-C17-5 | C17 | For any plan with no violations, every course comes after its prerequisites and each non-blocked term is within the credit range | Easy verification |
| P-C18-1 | C18 | `fix_plan` returns either a plan with no violations or a conflict, never both and never neither | Invariant (NFR-7.2) |
| P-C18-2 | C18 | Pinned and protected courses keep their terms | Invariant |
| P-C18-3 | C18 | No course is dropped: the output plan's codes are the input codes minus clean-up removals; otherwise there is a conflict | Invariant (Q1:A) |
| P-C18-4 | C18 | A valid plan comes back unchanged with no changes; fixing a fixed plan changes nothing | Idempotence |
| P-C18-5 | C18 | Every conflict has at least one relax option, and `add_semester` appears only when an extension term exists | Invariant |
| P-C19-1 | C19 | No recommendation is taken, unknown, or an overlap with a taken course; each has at least one covered skill | Invariant |
| P-C19-2 | C19 | The output is sorted by the BR-RNK-5 key; no avoided course ranks above a non-avoided course with the same number of new skills | Easy verification |
| P-C19-3 | C19 | Shuffling the order of hits within each skill gives the same output | Commutativity |
| P-C19-4 | C19 | No two placeable recommendations overlap | Invariant |
| P-C20-1 | C20 | After any plan change, every course not named in the change keeps its term and credits | Invariant (FR-7.4) |
| P-C20-2 | C20 | `add` then `remove` of the same course returns the original plan | Round-trip |
| P-C20-3 | C20 | Moving a course to its current term changes nothing; confirming an item twice equals once | Idempotence |
| P-C20-4 | C20 | Confirming then unconfirming an item not confirmed before returns the original profile | Round-trip |
| P-C20-5 | C20 | Stateful: a random sequence of at least 3 accepted edits keeps every earlier student choice that a later edit did not name | Stateful (PBT-06, FR-7.6) |

### Example-based tests (PBT-10)
From the acceptance criteria:

| Story | Example |
|---|---|
| US-1.3 | MATH 2940 pinned to SP27 stays in SP27 and counts toward SP27 credits; FA27 blocked gets no courses; "hardware" avoided ranks lower; a pin to FA29 gives the text error naming SP27 to FA28 |
| US-4.1 | Two courses with the same skills: the one with fewer missing prerequisites ranks higher; with CS 2110 completed, CS 2110 and its overlaps are absent |
| US-6.1 | The horizon ends at the earlier of graduation and FA28; pinned courses are placed first; an invalid proposal is fixed or turned into a conflict |
| US-6.2 | A fall-only course is never placed in spring; a course not offered for 2 years shows "uncertain" with its reason; a course with no history shows "uncertain" with the "check with the department or instructor" note |
| US-6.3 | Credits over the maximum give a conflict with `credit_range`; at 4 terms, `add_semester` is not offered; no partial plan is returned with a conflict |

---

## 9. Extension Compliance (Functional Design)

| Rule | Status | Note |
|---|---|---|
| PBT-01 Property identification | Compliant | Section 8 lists properties for C15 to C20, each with a category |
| PBT-02 to PBT-10 | N/A at this stage | Carried into Code Generation; generators and seeds noted in section 8 |
| SECURITY-03 Logging | Compliant | BR-ERR-2: counts, kinds, and timings only |
| SECURITY-05 Input validation | Compliant | BR-CRD-1, BR-PIN-1, BR-HOR-4, BR-EDT-3, BR-EDT-8, limits from `docs/technical-environment.md` |
| SECURITY-11 Secure design | Compliant | The LLM only proposes; the validator is the single gate (BR-VAL-2, BR-FIX-4) |
| SECURITY-15 Fail-safe defaults | Compliant | Invalid input raises typed errors with fixed public messages; the Fixer returns a conflict, never an invalid plan |
| Other SECURITY rules | N/A | Network, headers, secrets, and supply chain are not in U3's business logic (U5 and shared NFR stages) |
| RESILIENCY-01 Criticality | Compliant | Validator and Fixer are Critical; Ranker and Editor Medium (`application-design.md`) |
| RESILIENCY-10 Dependency isolation | Compliant | BR-ERR-4: a failing similarity call does not fail ranking |
| Other RESILIENCY rules | N/A | Deployment, monitoring, and DR are decided in the shared NFR stages |
