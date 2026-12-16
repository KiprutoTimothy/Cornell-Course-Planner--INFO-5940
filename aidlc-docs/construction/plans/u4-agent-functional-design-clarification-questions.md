# U4 Agent and Services - Functional Design Clarification Questions

**Stage**: CONSTRUCTION - Functional Design, Step 5 (follow-ups)
**Source**: answers in `u4-agent-functional-design-plan.md`, and the Unit 0 spike result recorded there
**Date**: 2026-12-16

Three answers need a follow-up before the design artifacts can be generated. Answer each with a letter (or text for X) after its `[Answer]:` tag. "(Recommended)" is the AI's suggestion, not a decision.

---

### Follow-up F1 (from Question 3): Limit on follow-up rounds for a vague goal
Question 3 was answered "B : Questions should make it logically deterministic". Option B keeps asking until the LLM says the goal is specific. That has no upper bound, and each round is one structured LLM call (about 33 s median in the spike), so it is neither deterministic nor bounded in time. Which do you mean?

A) Keep the LLM follow-up questions, with a hard cap of 3 rounds. After round 3 the goal plus the answers are mapped as an AI-generated career, with a note that the goal was broad (Recommended)

B) Make the follow-ups deterministic: fixed multiple-choice questions written in code (for example area of interest, then type of work), each answer narrowing to a career on the reviewed list. No LLM call for follow-ups. A student who matches nothing gets a live AI-generated mapping

C) Deterministic questions as in B first, then at most 1 LLM follow-up round if the goal is still not specific

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Follow-up F2 (from Question 4): Reviewed careers until U5's evaluation profiles exist
Question 4 was answered "C": map the careers in Erick's (U5) 10 evaluation profiles. That list does not exist yet, so U4 would be waiting on U5. What should U4 use until then?

A) Start with the 6 careers from option A (health data scientist, AI product manager, machine learning engineer, data analyst, software engineer, quantitative analyst). When Erick's list lands, add any missing careers and drop ones not used. The JSON format does not change (Recommended)

B) Start with only the 2 MVP journey careers (health data scientist, AI product manager) and add the rest when Erick's list lands

C) Ask Erick for the career list now and wait for it before drafting any mappings

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Follow-up F3 (from Questions 8 and 9): First-plan time budget after the spike
The spike measured 33 s median per structured call. Question 8 A has the LLM pick and place courses (one structured call, about 33 s). Question 9 B uses one LLM call per course for explanations (6 to 10 calls). Together with the skill map (about 33 s for non-reviewed careers), a first plan would take roughly 2 to 3 minutes, over the 90 s target (NFR-1.1). The spike's decision rule says U4 must move more steps into deterministic code. How should we resolve this?

A) Switch to Question 8 B (code picks the top-ranked courses; the LLM only assigns terms, a short output) and Question 9 A (one batched explanation call with short paragraphs). Estimated about 60 to 70 s for a non-reviewed career and about 35 s for a reviewed one (Recommended)

B) Keep Question 8 A, and switch Question 9 to A (one batched explanation call). Estimated about 100 s for a non-reviewed career and about 70 s for a reviewed one; over budget for non-reviewed careers

C) Keep Question 8 A and Question 9 B as answered, and record NFR-1.1 as not met in this design (an accepted deviation, logged for the team)

D) Switch to Question 8 B and Question 9 C (template explanations, no LLM). Estimated about 35 s for a non-reviewed career and under 10 s for a reviewed one; explanations become less specific

X) Other (please describe after [Answer]: tag below)

[Answer]:  A
