# Shared NFR Requirements Plan (system-wide)

**Stage**: CONSTRUCTION - NFR Requirements
**Scope**: System-wide, run once for all units (Units Generation Q7:A). Each unit's Functional Design adds only unit-specific NFRs.
**Owner**: Revanth (technical environment), QA review Erick (`unit-of-work.md` section 5, step 2). Started by Timothy on 2026-12-10.
**Inputs**: `requirements.md` section 5 (NFR-1 to NFR-8), `docs/technical-environment.md` (stack, configuration, logging, testing, CI), `application-design.md` (criticality, RESILIENCY-01), `unit-of-work.md`, U3 Functional Design (`construction/u3-planner/functional-design/`)
**Date**: 2026-12-10

**Note on prerequisites**: the rule file expects Functional Design before NFR Requirements. Here the NFRs are shared, and only U3 has a Functional Design so far. The questions below cover only gaps that the requirements and the technical environment leave open; the rest is carried over, not re-asked.

---

## Already Decided (carried over, not asked again)

| Area | Decision | Source |
|---|---|---|
| Stack | Python 3.12, uv, FastAPI, Jinja2, HTMX, Pydantic 2, LangGraph 1.x, Ollama, FastEmbed, Chroma, SQLite FTS5 | technical-environment.md |
| Models | `qwen3:8b` primary, `qwen3:4b` fallback by configuration, optional hosted model | technical-environment.md, NFR-6.3 |
| Performance target | First plan under 90 s, median profile, fastest laptop | NFR-1.1 |
| Timeouts and retries | 60 s per LLM call, 10 s per Roster request; 3 attempts per call | NFR-1.2, NFR-3.1 |
| Security | Headers, 127.0.0.1 binding, input limits, rate limit 10/min, no student data persisted, pinned dependencies, pip-audit | NFR-4 |
| Accessibility | WCAG 2.1 AA, text not color | NFR-5 |
| PBT framework (PBT-09) | Hypothesis 6.x, profiles `ci` and `dev` | technical-environment.md |
| Coverage | 90% on `catalog`, `prereq`, `planner`; 70% overall | technical-environment.md |
| CI | GitHub Actions on every push: ruff, mypy, pytest, coverage, pip-audit | technical-environment.md |

---

## Part 1: Planning Checklist

- [x] Step 1: Analyze inputs (requirements NFRs, technical environment, application design, U3 Functional Design)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions for the open gaps
- [x] Step 4: Store the plan
- [x] Step 5: Collect answers, check for ambiguity, add follow-ups if needed (answers received 2026-12-10; follow-ups F1 to F4 answered; no ambiguity left)

## Part 2: Generation Checklist

- [x] Step 6a: `aidlc-docs/construction/shared/nfr-requirements/nfr-requirements.md`: performance budget per step, reliability, availability and recovery, security, maintainability, usability, per-unit NFR hooks
- [x] Step 6b: `aidlc-docs/construction/shared/nfr-requirements/tech-stack-decisions.md`: confirmed stack with rationale, plus any decisions from the answers
- [x] Step 6c: Extension compliance summary (Security, Resiliency including RESILIENCY-02 and RESILIENCY-04, PBT-09)
- [x] Step 7: Present the completion message
- [x] Step 8: Get explicit approval
- [x] Step 9: Log approval, update `aidlc-state.md`

---

## Questions

Put a letter (or text for X) after each `[Answer]:` tag. "(Recommended)" is the AI's suggestion, not a decision.

### Question 1: Who answers and approves this stage
The Construction plan names Revanth as owner and Erick as QA for the shared NFR stages.

A) Revanth answers, Erick reviews, and the team approves at one gate

B) Timothy answers now to save time; Revanth and Erick review the generated documents before approval (Recommended, given the December 16 deadline)

C) Timothy answers and approves alone

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Revanth answers, Erick reviews, and the team approves at one gate

### Question 2: Performance budget before the model spike
The Unit 0 spike (Revanth) has not run yet, so the real time per LLM call is unknown. NFR-1.1 needs the 90 seconds split across the first-plan steps.

A) Set a provisional budget now (skill mapping 20 s, search and ranking 5 s, prerequisite checks 2 s, proposal with up to N retries 55 s, validate and fix 1 s, explanations 7 s), and replace it with measured numbers after the spike (Recommended)

B) Leave the budget empty until the spike runs; record only the 90-second total

C) Set the budget now and treat it as fixed; the agent design must fit it

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Set the provisional budget to save on the calls and then the spike can generate the measured numbers

### Question 3: Placement retries (FR-6.3)
FR-6.3 says the LLM gets the validator's errors and retries "a fixed number of times" before the deterministic Fixer runs. This is separate from the 3 attempts per call in NFR-3.1. How many placement retries?

A) 1 retry, then the Fixer (fastest; the Fixer does most repair work) (Recommended, for the 90-second target)

B) 2 retries, then the Fixer

C) 3 retries, then the Fixer

X) Other (please describe after [Answer]: tag below)

[Answer]: Retry then fixer

### Question 4: Time budget for the deterministic code
U2 and U3 run on every plan and every chat edit. Should they have their own time limit?

A) Yes: validate plus fix under 1 second, ranking under 2 seconds for up to 200 candidates, prerequisite evaluation under 50 ms per course, all on the fixture catalog in CI (Recommended)

B) No separate limit; only the 90-second total is measured

X) Other (please describe after [Answer]: tag below)

[Answer]: Yes: The validation should be fast so the 1s and 2s times will work well

### Question 5: Availability and recovery (RESILIENCY-02)
The app runs locally with no deployment. What recovery target applies?

A) No uptime target. Recovery = restart the container (sessions are lost by design); the snapshot and index are rebuilt from the committed snapshot with one documented command. Target: back to working in under 10 minutes on any team laptop (Recommended)

B) Same as A, plus a demo-day backup: a second laptop already set up and tested before the demo

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Keep track of the changes

### Question 6: Deployment and rollback (RESILIENCY-04, deferred here)
There is no deployment. How is a bad change rolled back?

A) `git revert` of the commit on `main`; CI must be green before each stage approval; the demo runs from a tagged commit that passed the evaluation (Recommended)

B) `git revert` only, with no tag

X) Other (please describe after [Answer]: tag below)

[Answer]: git revert from main

### Question 7: Session capacity
Sessions live in memory with a 60-minute idle timeout. The app is used by one student at a time on a laptop, plus the evaluation runner.

A) Cap at 20 active sessions; the oldest idle session is removed first when the cap is reached. No other scaling requirement (Recommended)

B) No cap; single-user use only

X) Other (please describe after [Answer]: tag below)

[Answer]: A: cap at 21 active sessions

### Question 8: Coverage gates under the deadline
The technical environment requires 90% line coverage on `catalog`, `prereq`, and `planner`, and 70% overall, with 6 days left.

A) Keep the gates as written (Recommended: the deterministic modules are the safety layer for FR-6.7 and NFR-2.3)

B) Keep 90% on `prereq` and `planner`; lower `catalog` to 80% and overall to 60%

C) Lower all gates by 10 points

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Use the deterministic approach

### Question 9: Tuning the "topics to avoid" threshold (from U3 F3:A)
U3 uses a cosine-similarity threshold (default 0.7) to decide that a course matches an avoided topic. How is the value checked?

A) Calibrate it once on the 10 evaluation profiles: for 5 sample topics, two members label which of the top 30 matches are really about the topic, then pick the threshold with the best agreement; record it in `.env.example` (Recommended)

B) Keep 0.7 without calibration

X) Other (please describe after [Answer]: tag below)

[Answer]: A: Calibrate based on the evals

### Question 10: Credit-limit table (from U3 F1:B)
U3 prefills the credit maximum from a team-written table, with a source for each row. Where does it live, and who fills it?

A) A JSON file in the repository (`data/credit_limits.json`), validated with a Pydantic model at startup; Carey (vision and requirements) fills the rows from official college pages before December 13; rows without a source are ignored (Recommended)

B) Same file, filled by Timothy (U3 owner)

C) No table for the MVP; the student always enters the maximum

X) Other (please describe after [Answer]: tag below)

[Answer]: C: The student has the final say
---

## Follow-up Questions (Step 5)

### Follow-up F1: Whose answers these are (from Question 1)
Question 1's answer is "Revanth answers, Erick reviews, and the team approves at one gate". The answers in this file were entered from Timothy's session.

A) These answers are Revanth's (or agreed with him); generate now, and Erick reviews before the team approves

B) These answers are Timothy's draft; generate now, and Revanth confirms or changes them during the review before the team approves (Recommended)

C) Wait: Revanth must answer this file himself before generation

X) Other (please describe after [Answer]: tag below)

[Answer]: A
### Follow-up F2: Number of placement retries (from Question 3)
The answer is "Retry then fixer", without a number.

A) 1 retry, then the Fixer (Recommended)

B) 2 retries, then the Fixer

C) 3 retries, then the Fixer

X) Other (please describe after [Answer]: tag below)

[Answer]: B: 2 is a nice balance betweeen speed and efficiency
### Follow-up F3: Demo tag (from Question 6)
The answer is "git revert from main". Should the demo also run from a tagged commit that passed CI and the evaluation?

A) Yes: `git revert` on `main` for rollback, plus a `demo` tag on the last commit that passed CI and the evaluation (Recommended)

B) No: `git revert` on `main` only

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Follow-up F4: No credit-limit table changes the approved U3 design (from Question 10)
Question 10's answer (C: no table, the student always enters the maximum) reverses U3 Functional Design F1:B, which was approved with a table that prefills the maximum.

A) Yes, drop the table. Update the approved U3 documents: remove `CreditLimitEntry`, `credit_max_source`, and `default_credit_max`; BR-CRD-2 becomes "the student enters the minimum and maximum". Log the change in `audit.md` (Recommended: less work before the deadline)

B) No, keep the table as approved in U3; change this answer to A or B

X) Other (please describe after [Answer]: tag below)

[Answer]: A
