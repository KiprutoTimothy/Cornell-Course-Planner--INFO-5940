# U2 Prerequisite Engine - Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (per unit)
**Unit**: U2 Prerequisite Engine (module `prereq`), owner Carey
**Components**: C9 Rule Model, C10 Pattern Parser, C11 Parse Checks, C12 Prerequisite Evaluator, C13 Chain Builder, C14 Checklist Builder (CR-1)
**Primary stories**: US-1.4, US-5.1, US-5.2, US-5.3 (contributing: US-10.1, US-4.1 through U3's ranker)
**Inputs**: `unit-of-work.md` (U2), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C9 to C14), `services.md` (flows 1 to 4), `requirements.md` (FR-1.9, FR-5, NFR-2.2), `stories.md`, `docs/technical-environment.md` (Example 2, Example 3, PBT standards), shared NFR Requirements (NFR-S-PERF-4), U3 code summary (D9: clause IDs must not look like course codes)
**Date**: 2026-12-16

---

## Part 1: Planning Checklist

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, flows, the seeded contract in `src/course_planner/prereq/`, U3's use of it)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (section below)
- [x] Step 4: Store the plan
- [x] Step 5: Collect answers and check for ambiguity (see "How the answers were given")

## Part 2: Generation Checklist

- [x] Step 6a: `domain-entities.md`: C9 rule types and `StoredRule`; `PatternParse`; `ParseCheckResult`; `Verdict` (with `assumptions`); `PrereqChain` and its nodes; `Checklist` and `ChecklistItem`; ID formats for course items and clause items
- [x] Step 6b: `business-rules.md`: pattern grammar and default "and/or" reading (FR-5.2, FR-5.6); clause recognition and clause IDs; the five parse checks (FR-5.3); evaluator rules (FR-5.4, FR-5.5, FR-5.7, FR-5.8, FR-5.11); chain rules (FR-5.9); checklist rules (FR-1.9.2, FR-1.9.3, FR-5.7); input limits
- [x] Step 6c: `business-logic-model.md`: algorithms for `parse_simple`, `check_llm_parse`, `evaluate`, `build_chain`, `build_checklist`; where they sit in `services.md` flows; error handling
- [x] Step 6d: Testable Properties section (PBT-01) per component, each tagged with its category, plus example cases from the stories (PBT-10)
- [x] Step 6e: Validate content (Mermaid syntax, text alternatives)
- [x] Step 6f: Extension compliance summary (Security, Resiliency, PBT)
- [x] Step 7: Present the completion message
- [x] Step 8: Get explicit approval (Carey, 2026-12-16)
- [x] Step 9: Log approval, mark Functional Design for U2 done in `aidlc-state.md`

`frontend-components.md` is not needed. U2 has no UI; the checklist and verdict display are in U5.

---

## How the answers were given

Carey asked on 2026-12-16 (deadline day) for U2 to be completed in one pass: "complete the my part listed on teh Open units-of-work.md". Following the precedent of U3 Question 2 ("AI interpretation; Timothy can override"), each question below has the recommended option applied as an **AI interpretation**. Carey reviews them at the Functional Design gate and can override any answer; an override goes back through this plan and the code.

---

## Questions

### Question 1: What the Pattern Parser accepts (FR-5.2)
FR-5.2 lists single course, "A or B", "A and B", and comma lists. Real roster text often adds "or equivalent", "permission of instructor", parentheses, cross-listed codes ("CS 2110/ENGRD 2110"), and a shared subject ("MATH 1110 or 1910"). What should the deterministic parser accept?

A) Course codes, "and", "or", commas, semicolons, parentheses, "/" between codes, a bare number after a connector that takes the previous subject, and two standard clauses: permission of instructor (and its usual wordings) and "or equivalent". Any other word sends the text to the LLM (Recommended)

B) Only the FR-5.2 list: codes, "and", "or", commas. Everything else goes to the LLM

C) Option A plus "recommended" and class-standing phrases

X) Other

[Answer]: A (AI interpretation, Carey can override). Fewer LLM parses at ingestion, and every accepted text is fully covered by the grammar, so nothing is guessed.

### Question 2: Serial lists "A, B, or C" (FR-5.6)
FR-5.6 says commas separate ANDed groups. Read strictly, "CS 1110, CS 1112, or CS 1133" becomes "CS 1110 and CS 1112 and (or CS 1133)", which is clearly wrong.

A) When every comma group before the last is a single course or clause and the last group starts with "or" (or "and"), read the whole text as one list joined by that word. In all other cases FR-5.6 applies as written, and a group that starts with "or" or "and" joins everything before it with that word (Recommended)

B) Always apply FR-5.6 literally and let such texts go to the LLM

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 3: Clause IDs (CR-1, U3 D9)
A clause ID must stay the same every time the same rule is loaded, must be unique within one course's rule (U3 domain entities), and must never look like a course code (U3 D9).

A) A lowercase slug of the clause text ("permission-of-instructor", "or-equivalent", "a-course-in-linear-algebra"), at most 48 characters, with "-2", "-3" added when the same slug appears again in the same rule. IDs need not include the course, because confirmations are already stored per course (FR-1.9.4) (Recommended)

B) Include the course in the ID ("cs4780-or-equivalent")

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 4: Catalog existence check for subjects that are not loaded (FR-5.3 b)
Only 8 subjects are loaded. Rules often name courses in other subjects (PHYS 1112). Should a code from an unloaded subject fail the catalog existence check?

A) No. The check applies to codes whose subject is loaded; codes from other subjects cannot be checked and do not fail. They still appear in checklists with a "not in loaded catalog" note (C2:A) (Recommended)

B) Yes, any code not in the catalog marks the rule unverified

X) Other

[Answer]: A (AI interpretation, Carey can override). Option B would mark most cross-department rules unverified.

### Question 5: Two-parse agreement (FR-5.3 d)
Two LLM parses can say the same thing in different shapes (different order, nesting, or clause IDs). When do they agree?

A) When their canonical forms are equal: nested groups of the same kind flattened, single-item groups unwrapped, duplicates removed, items sorted, and clauses compared by their normalized text (not by ID) (Recommended)

B) Only when the JSON is identical

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 6: Which missing path the Chain Builder marks (FR-5.9, US-5.3, U3 BR-RNK-3)
"Shortest missing path" can mean the fewest courses at the first level, or the fewest courses overall, counting each course's own prerequisites.

A) Fewest courses overall: the smallest set of not-yet-taken courses that, together with the taken ones, satisfies the target and every course in the set, down to courses with no rule. Clauses count 0 courses (BR-RNK-3). Ties: fewer clauses, then course codes A to Z. Unverified rules count only the course itself (their logic is not trusted, FR-5.7) (Recommended)

B) Fewest courses at the first level only (what the evaluator's `missing` already gives)

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 7: Cycles and depth in the chain
Catalog data can contain cycles (A needs B, B needs A) and very deep chains.

A) Stop at a course already on the current path (mark it "cycle") and below `max_depth` (default 6, mark "depth limit"); such a course counts as itself only. The result says `has_cycle` or `truncated` so the UI can explain it. A node cap (400) protects against very wide rules (Recommended)

B) Raise an error on a cycle

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 8: Where the "assumption used" note lives (FR-5.6, US-5.1)
`component-methods.md` C12 lists `Verdict.assumptions`, but the seeded evaluator has no way to receive them.

A) `evaluate` gets an optional `assumptions` argument that is copied to `Verdict.assumptions`, and `evaluate_stored(stored, taken, confirmed_clauses)` passes the stored rule's fields in one call. Existing callers keep working (Recommended)

B) The UI reads `StoredRule.assumptions` itself

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 9: Prerequisite and corequisite labels in the text
Roster text often starts with "Prerequisite:" and sometimes holds both a prerequisite and a corequisite sentence.

A) The Pattern Parser removes one leading label ("Prerequisite:", "Prerequisites:", "Corequisite:", "Prerequisite or corequisite:"). Text with a second label or a second sentence goes to the LLM. Splitting prerequisite from corequisite text stays with ingestion (U1 and U4) (Recommended)

B) U2 splits combined text into prerequisite and corequisite parts

X) Other

[Answer]: A (AI interpretation, Carey can override).

### Question 10: Checklist label for "or equivalent"
A rule like "INFO 2950 or equivalent, CS 1110 or equivalent" has two "or equivalent" clauses. The exact catalog text is the same for both.

A) Each clause is its own item with its own ID ("or-equivalent", "or-equivalent-2"). The label is the exact clause text, and the item also lists the course codes in the same "or" group as context ("for INFO 2950"), so the student knows which one they confirm (Recommended)

B) One shared item for all "or equivalent" clauses in the rule

X) Other

[Answer]: A (AI interpretation, Carey can override).
