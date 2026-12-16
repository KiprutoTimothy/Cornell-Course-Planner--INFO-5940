# Construction Resume Questions

**Stage**: CONSTRUCTION - session resume (before Functional Design)
**Date**: 2026-12-10

## Context
- `aidlc-state.md`: Inception complete. The first unchecked item is **Functional Design** (Construction).
- The state file says Construction is **on hold** until the team reviews the provisional Construction plan (`execution-plan.md`; `unit-of-work.md` section 5).
- That plan puts three steps before any per-unit Functional Design: the Unit 0 model spike (Revanth), the contracts step (Revanth, reviewed by all), and the shared NFR Requirements and NFR Design (Revanth, Erick). None of these has been recorded in `audit.md`, and no application code exists yet.
- The provisional dates (Nov 29 to Dec 11) have passed. The hard deadline is **2026-12-16**, 6 days from today.
- No Construction plan file exists yet, so Functional Design starts at Step 1 of `construction/functional-design.md`.

## Question 1
Has the team finished its review of the provisional Construction plan, so the hold can be lifted?

A) Yes, the review is done and the plan stands as written

B) Yes, the review is done, but the plan changes (describe the changes after [Answer]:)

C) No, the review is not done; keep Construction on hold

X) Other (please describe after [Answer]: tag below)

[Answer]: A (from chat, Timothy, 2026-12-10: "Using the AI-DLC, continue with the workflow in the construction phase so the holds are done")

## Question 2
Where should Construction start in this session?

A) Follow the plan: Unit 0 model spike and contracts step first (U4, Revanth), then the shared NFR stages, then per-unit Functional Design

B) Start Functional Design for U3 Planner (Timothy) now. U3 is deterministic and needs no model; the spike, contracts step, and shared NFR stages run in parallel with other members

C) Start Functional Design for a different unit (name it after [Answer]:)

D) Shorten the process because of the deadline: skip or merge stages (describe after [Answer]:)

X) Other (please describe after [Answer]: tag below)

[Answer]: Not chosen explicitly. The chat answer was "continue with the workflow in the construction phase". AI interpretation: start the next AI-DLC stage, Functional Design, with U3 Planner (option B). Reason: the Unit 0 spike needs Ollama on the team's fastest laptop, and Ollama is not installed on this machine; the spike and the contracts step are owned by Revanth. U3 Functional Design is technology-agnostic and needs no model. The spike, contracts step, and shared NFR stages stay open for Revanth and Erick. Timothy can override this.

## Question 3
Should the Construction dates in `unit-of-work.md` section 5 be re-planned for the time left (Dec 10 to Dec 16)?

A) Yes, re-plan the dates as part of this resume

B) No, leave the dates as they are

X) Other (please describe after [Answer]: tag below)

[Answer]: No answer given. Dates left unchanged for now; open item.
