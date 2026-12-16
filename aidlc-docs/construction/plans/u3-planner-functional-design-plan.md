# U3 Planner - Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (per unit)
**Unit**: U3 Planner (module `planner`), owner Timothy
**Components**: C15 Planning Models, C16 Offering and Credit Rules, C17 Plan Validator, C18 Plan Fixer, C19 Recommendation Ranker, C20 Plan Editor
**Primary stories**: US-1.3, US-4.1, US-6.1, US-6.2, US-6.3 (contributing: US-1.1, US-1.2, US-1.4, US-5.3, US-7.1, US-7.3, US-8.1)
**Inputs**: `unit-of-work.md` (U3), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C15 to C20), `services.md` (flows 1 to 3), `requirements.md` (FR-1, FR-4, FR-5.10, FR-5.11, FR-6, FR-7, NFR-7), `stories.md`
**Date**: 2026-12-10

---

## Part 1: Planning Checklist

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, flows)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (section below)
- [x] Step 4: Store the plan
- [x] Step 5: Collect answers, check for ambiguity, add follow-up questions if needed (answers received 2026-12-10; follow-ups F1 to F4 prefilled from the edited answers; no ambiguity left)

## Part 2: Generation Checklist (runs after the answers)

- [x] Step 6a: `domain-entities.md`: C15 models (`StudentProfile`, `ConfirmedPrerequisites`, `Term`, `Plan`, `PlannedCourse`, `Violation` and `ViolationKind`, `PlanChange`, `ProfileChange`, `FixResult`, `PlanConflict`, `EditResult`, `Recommendation`, `OfferingStatus`), their fields, constraints, and relationships; what U3 consumes from U1 (`CatalogStore`) and U2 (`evaluate`, `Verdict`, `build_chain`)
- [x] Step 6b: `business-rules.md`: plan horizon (FR-6.1); term-type offering and "uncertain" rules (FR-6.4); credit range (FR-6.5); prerequisite and corequisite order (FR-6.5, FR-5.11); forbidden overlaps (FR-4.4, FR-5.10); unavailable terms (FR-1.6); fixed courses (FR-1.4, FR-6.2); ranking rules (FR-4.3, FR-4.4); edit rules (FR-7.1, FR-7.4); conflict options (FR-6.6); input validation rules per field
- [x] Step 6c: `business-logic-model.md`: algorithms for `plan_terms`, `offering_status`, `validate_plan`, `fix_plan` (repair order and stop condition), `rank_candidates` (scoring and tie-breaks), `apply_plan_change` and `apply_profile_change`; how they sit in flows 1 to 3 of `services.md`; error handling
- [x] Step 6d: Testable Properties section (PBT-01) for each of C15 to C20, each tagged with its PBT category, plus the example-based cases from the stories' acceptance criteria (PBT-10)
- [x] Step 6e: Validate content (Mermaid syntax, text alternatives) per `common/content-validation.md`
- [x] Step 6f: Extension compliance summary (Security, Resiliency, PBT)
- [x] Step 7: Present the completion message
- [x] Step 8: Get explicit approval
- [x] Step 9: Log approval, mark Functional Design for U3 done in `aidlc-state.md`

`frontend-components.md` is not needed. U3 has no UI; the UI is in U5.

---

## Questions

Answer each question by putting a letter (or text for X) after its `[Answer]:` tag. Where an option says "(Recommended)", it is the AI's suggestion, not a decision.

### Question 1: What the Fixer may do
US-6.3 says the app must not "silently drop courses", and FR-6.6 asks the student what to relax. `component-methods.md` says the Fixer can "move or drop" courses. What may the Fixer (C18) change?

A) Move courses only. Fixed courses never move. If moves cannot make the plan pass the validator, return a `PlanConflict` (FR-6.6) and drop nothing (Recommended)

B) Move courses first, then drop the lowest-ranked non-fixed courses, and list every drop in `changes` so the student sees it

C) Move courses first. If one violation can only be fixed by a drop, return a `PlanConflict`; drop without asking only to fix forbidden overlaps inside the plan (keep the higher-ranked course)

X) Other (please describe after [Answer]: tag below)

[Answer]: A: For fixed courses, since they are determined by the student to stay on track, they should stay inplace, and in cases where they are not able to be moved, then we can apply the plan conflict

### Question 2: Credit minimum per term
FR-6.5 says each term's credits must be within the student's range. Is a term under the minimum a violation?

A) Yes, both minimum and maximum are enforced in every planned term

B) Only the maximum is a violation. A term under the minimum gets a visible note, because the career course list may simply be short (Recommended)

C) Minimum and maximum are enforced, except in the last planned term

X) Other (please describe after [Answer]: tag below)

[Answer]: A: If its below the minimum then the student would not count as being a full time student and for the max is is also fixed based on the major 

### Question 3: Placing courses that are not "Met"
The validator checks prerequisites using courses taken plus courses in earlier terms of the plan. How should each verdict be treated?

A) **Met** (including Met student-confirmed): allowed. **Not met**: a violation, unless the missing courses are placed in earlier terms, which turns it into Met. **Needs review**: allowed and shown with its verdict; the validator enforces order only for the course codes the rule names (Recommended)

B) Same as A, but **Needs review** courses are not placed; they appear only in the recommendation list

C) Same as A, but **Needs review (unverified parse)** courses are not placed, while other Needs review courses are allowed

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Question 4: Offering terms for "uncertain" and unknown courses
FR-6.4: a course is placed only in a term type (fall or spring) it was offered in, and a course not offered in the last 2 years carries an "uncertain" warning. Which terms may such courses use?

A) Not offered in the last 2 years but has older history: only the term types in its history, with the warning. No history at all: any term, with the warning (Recommended)

B) Both cases: any term, with the warning

C) Both cases: only term types in its history; a course with no history is not placed

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Courses without history should be flagged to give the student a heads up and they can look into it further or contact the instructor  

### Question 5: Ranking formula (C19)
FR-4.3: skill coverage plus prerequisite reachability, and topics to avoid lower the rank. How should these combine?

A) Ordered keys: (1) number of mapped skills covered, high to low; (2) missing prerequisite courses (from U2's chain), low to high; (3) avoided-topic match moves the course below every non-matching course with the same skill coverage; (4) course code as the final tie-break (Recommended)

B) One weighted score, for example `2 x skills covered - 1 x missing prerequisites - 3 if avoided topic`, with the weights in configuration

C) Avoided-topic courses go to the bottom of the whole list; the rest use keys 1, 2, and 4 of option A

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Mapping the skills level from the courses taken is the right approach as it gives the ground truth

### Question 6: Matching "topics to avoid"
`avoid_topics` is free text (FR-1.5). How does the ranker decide that a course matches an avoided topic?

A) Split the text on commas and semicolons, then match each term case-insensitively against the course title and description as a whole word (Recommended)

B) Same as A, but match against the title only

C) Use the search index (U1) similarity between each avoided topic and the course, with a threshold

X) Other (please describe after [Answer]: tag below)

[Answer]: C: Conduct a similarity search and compare them against the baseline
### Question 7: Fixed (pinned) courses that break a rule
A student can pin a course to a term (FR-1.4) where it breaks a rule: its prerequisites are not met by then, it is not offered in that term type, or it pushes credits over the maximum. What happens?

A) Pins are respected and never moved. The violation is reported as a `PlanConflict` that names the pinned course, and the student decides (Recommended)

B) Pins are respected; the violation is shown as a warning on the course, and the rest of the plan must still pass

C) The pin is rejected at profile entry with a text error, using the same checks as the validator

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Flag it then let the student have the agency

### Question 8: Courses with variable credits
Some Cornell courses list a credit range (for example 1 to 4). What credit value does a planned course use?

A) The catalog maximum, changeable with the `set_credits` edit (FR-7.1) (Recommended)

B) The catalog minimum, changeable with `set_credits`

C) The value the LLM proposes, checked to be within the catalog range

X) Other (please describe after [Answer]: tag below)

[Answer]: A and B: The student should have a view of the ranges and then they will decide on their own based on the needs of the student. They should be prompted to make the selection. At first present the min, but make sure the student knows this field can be edited to increase the creds.

### Question 9: The "add a semester" option in a conflict
FR-6.6 offers "an added semester within the 4-semester limit". The horizon is Spring 2027 to the earlier of the graduation term and Fall 2028, minus unavailable terms. What does "add a semester" mean?

A) Extend the plan past the stated graduation term, up to Fall 2028; offered only when the plan has fewer than 4 terms (Recommended)

B) Re-open a term the student marked unavailable

C) Offer both A and B as separate options, each only when possible

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Present the option only when there is available semesters. 

### Question 10: Repairing after a chat edit
After a chat edit (flow 2) the Validator can fail and the Fixer runs. Should the course the student just changed be protected from the Fixer?

A) Yes. For that repair, the just-edited course is treated like a fixed course; if the plan can't pass without moving it, the edit is explained as not possible and the old plan is kept (Recommended)

B) No. The Fixer may move any non-fixed course, including the one just edited, and reports the move

X) Other (please describe after [Answer]: tag below)

[Answer]: A: The student has the final say

### Question 11: Forbidden overlaps inside a plan
FR-5.10 checks forbidden overlaps against completed courses and inside the same plan. For two overlapping courses that are both recommended, where is it handled?

A) In the ranker: when two candidates overlap, only the higher-ranked one is offered for placement, so the plan never contains both; the validator still checks it (Recommended)

B) Only in the validator and fixer: an overlap inside the plan is a violation handled under Question 1

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Based on the rank, choose the course with the strongest fit 

---

## Follow-up Questions (Step 5)

Most answers are clear. These four need one more choice before generation, because the answer text adds detail that the chosen option does not cover.

### Follow-up F1: Credit maximum and short terms (from Question 2)
The answer to Question 2 says "for the max its major variant". The current design uses the `credit_min` and `credit_max` that the student enters in the profile (FR-1.1). Also, under answer A, a term with too few career courses to reach the minimum breaks a rule, and the Fixer can only move courses (Question 1:A).

Which is right?

A) The range is the one the student enters, which they set to their own college or major limit. A term that can't reach the minimum by moving courses becomes a `PlanConflict`, and the student picks what to relax (FR-6.6: credit range, number of courses, or added semester) (Recommended)

B) Same as A, but the app also suggests a default maximum per college or major from a small table the team writes, and the student can change it

C) Same as A, but a term under the minimum only because there are no more career courses is filled with a "free elective" placeholder rather than a conflict

X) Other (please describe after [Answer]: tag below)

[Answer]: B (prefilled 2026-12-10 from Timothy's edited Question 2 answer: "for the max is is also fixed based on the major"). Interpretation: the profile's maximum is pre-filled from a per-college or per-major table the team writes (values from official college rules only, never invented); the student can still edit it; with no table entry the student enters it. Under-minimum terms that moves cannot fix become a `PlanConflict`, as in A.

### Follow-up F2: Skills already covered by courses taken (from Question 5)
The answer to Question 5 says the skill level should be mapped "from the courses taken" as the ground truth. Option A's first key counts how many mapped skills a candidate course covers. Should courses the student has already taken change that count?

A) Yes. Key 1 counts only the mapped skills that the student's completed and in-progress courses do not already cover. A course that adds new skills ranks above one that repeats skills the student already has (Recommended)

B) No. Key 1 counts all mapped skills the course covers, whatever the student has taken; the answer's comment only explains why skills come first

X) Other (please describe after [Answer]: tag below)

[Answer]: A (prefilled 2026-12-10 from Timothy's edited Question 5 answer: "Mapping the skills level from the courses taken is the right approach as it gives the ground truth").

### Follow-up F3: Similarity for topics to avoid (from Question 6)
The answer is a similarity search with a threshold of 0.7. The search in U1 is hybrid (keyword plus vector), and the hybrid scores are not on a 0 to 1 scale. U3 would also need a new function from U1 to compare a topic with a course.

A) Use the cosine similarity of the embeddings only (the vector part of U1's index): embed each avoided topic (split on commas and semicolons), compare it with each candidate course's title-plus-description embedding, and treat 0.7 or more as a match. The 0.7 is a configuration value. U1 adds `similarity(text, code) -> float` to `CatalogStore`, owned by Addis (Recommended)

B) Same as A, but compare with the title embedding only

C) Use the hybrid score from U1, normalized to 0 to 1 within each query, with 0.7 as the cut

X) Other (please describe after [Answer]: tag below)

[Answer]: A (prefilled 2026-12-10 from Timothy's edited Question 6 answer: "Conduct a similarity search and compare them against the baseline"). Interpretation: the "baseline" is the configured cosine threshold `avoid_similarity_threshold`; its default is 0.7, from the first answer, and the team tunes it on the evaluation profiles.

### Follow-up F4: When the student picks variable credits (from Question 8)
The answer is that the student sees the credit range and is prompted to choose. The courses are only known after ranking, and the first plan must appear within 90 seconds (NFR-1.1) without stopping for input. Which value does the first plan use, and when is the student prompted?

A) The first plan uses the catalog maximum. Each variable-credit course shows its range and a "choose credits" prompt. The student's choice is applied with the `set_credits` edit (FR-7.1), and the plan is re-checked incrementally (FR-7.4) (Recommended)

B) Same as A, but the first plan uses the catalog minimum

C) The first plan uses whichever value fits the term's credit range best (maximum if it fits, otherwise lower), and then the prompt as in A

X) Other (please describe after [Answer]: tag below)

[Answer]: B (prefilled 2026-12-10 from Timothy's edited Question 8 answer: "At first present the min, but make sure the student knows this field can be edited to increase the creds"). The first plan uses the catalog minimum; each variable-credit course shows its range and an editable credits field (`set_credits`).
