# Shared NFR Requirements (system-wide)

**Stage**: CONSTRUCTION - NFR Requirements
**Scope**: All units (U1 to U5), run once (Units Generation Q7:A). Unit Functional Designs add only unit-specific NFRs.
**Owner**: Revanth; QA review Erick; approval by the team at one gate (Q1:A, F1:A)
**Decisions used**: `construction/plans/shared-nfr-requirements-plan.md` Q1 to Q10 and F1 to F4
**Base**: `requirements.md` section 5 (NFR-1 to NFR-8) and `docs/technical-environment.md`. This document refines them; it does not repeat what they settle.

---

## 1. Performance

### 1.1 First-plan budget (NFR-1.1, Q2:A) - provisional
The 90-second target is split across the first-plan flow (`services.md` flow 1). These numbers are **provisional**. The Unit 0 spike (Revanth) replaces them with measured values, recorded in `audit.md` and in U4's Functional Design.

| Step | Budget (s) | Owner unit |
|---|---|---|
| Skill mapping (LLM) | 20 | U4 |
| Search and ranking | 5 | U1, U3 |
| Prerequisite checks | 2 | U2 |
| Placement proposal, first attempt plus up to 2 retries (F2:B) | 55 | U4 |
| Validate and fix | 1 | U3 |
| Explanations (LLM) | 7 | U4 |
| **Total** | **90** | |

- The budget has no spare margin. If the spike shows one placement call takes more than about 18 seconds (55 s / 3 calls), the spike decision rule applies (`unit-of-work.md` section 4): U4 moves more steps into deterministic code before wave 2, or the retry count drops to 1.
- Measured by the evaluation runner per profile (`docs/technical-environment.md`, Performance Standards).

### 1.2 Placement retries (FR-6.3, Q3, F2:B)
- **NFR-S-PERF-1**: The LLM proposes a placement; on validator failure it gets the violations and retries **up to 2 times** (3 proposals in total). Then the deterministic Fixer runs.
- This is separate from the 3 transport attempts per LLM call (NFR-3.1). A transport retry inside one proposal does not use up a placement retry, but it counts against the 55-second step budget.

### 1.3 Deterministic code budget (Q4:A)
Measured in CI on the fixture catalog, as pytest timing tests:

| ID | Operation | Limit |
|---|---|---|
| NFR-S-PERF-2 | `validate_plan` plus `fix_plan` on a 4-term plan | under 1 s |
| NFR-S-PERF-3 | `rank_candidates` for up to 200 candidates (similarity calls included, U1 index warm) | under 2 s |
| NFR-S-PERF-4 | `evaluate` for one course | under 50 ms |

---

## 2. Reliability

| ID | Requirement | Source |
|---|---|---|
| NFR-S-REL-1 | LLM calls: 60 s timeout, 3 attempts (tenacity), then a generic error that keeps the student's inputs and current plan | NFR-1.2, NFR-3.1 |
| NFR-S-REL-2 | A plan reaches the student only through the validator; a Fixer conflict goes to the student as a choice, never as an invalid plan | FR-6.7, U3 BR-FIX-4 |
| NFR-S-REL-3 | A failed similarity call does not fail ranking; the list is marked "topics to avoid not applied" | U3 BR-ERR-4 |
| NFR-S-REL-4 | Shallow health check (app up) and deep health check (model runtime reachable, catalog and index loaded); the UI says what is wrong and how to fix it | NFR-3.2, RESILIENCY-06 |
| NFR-S-REL-5 | Global error handler: logs, returns a safe page with no stack trace | NFR-3.3 |

---

## 3. Availability and Recovery (RESILIENCY-02, Q5:A)

- **NFR-S-AV-1**: No uptime target. The app runs on demand on one laptop.
- **NFR-S-AV-2**: Recovery is a container restart. Sessions are lost by design (FR-1.7).
- **NFR-S-AV-3**: The catalog database and index can be rebuilt from the committed snapshot with one documented command. Target: back to working in **under 10 minutes** on any team laptop, following the README.
- **NFR-S-AV-4**: Changes are tracked: every code change is a commit on `main` and every workflow decision is in `audit.md` (Q5 answer "keep track of the changes").

## 4. Change and Rollback (RESILIENCY-04, Q6, F3:A)

- **NFR-S-CHG-1**: There is no deployment. Rollback is `git revert` of the bad commit on `main`.
- **NFR-S-CHG-2**: CI is green before each Construction stage approval (`docs/technical-environment.md`, CI/CD gates).
- **NFR-S-CHG-3**: The demo runs from a `demo` tag on the last commit that passed CI and the evaluation runner. Moving the tag is a team decision, logged in `audit.md`.

## 5. Capacity (Q7)

- **NFR-S-CAP-1**: At most **21** active in-memory sessions. When a 22nd starts, the session idle the longest is removed first. Sessions also expire after 60 minutes idle (FR-1.7).
- **NFR-S-CAP-2**: No other scaling requirement: one local user plus the evaluation runner.

## 6. Security (Security Baseline)

All of NFR-4 applies unchanged. Additions from this stage:

| ID | Requirement | Source |
|---|---|---|
| NFR-S-SEC-1 | Session eviction (NFR-S-CAP-1) leaves no student data on disk | FR-1.7, SECURITY-01 |
| NFR-S-SEC-2 | The avoid-topic threshold and the placement retry count are configuration values in `.env.example`, validated by `Settings` at startup (integer and range checks) | SECURITY-09, NFR-6.3 |
| NFR-S-SEC-3 | Timing tests and logs record durations and counts only, never profile content | NFR-4.2, SECURITY-03 |

## 7. Maintainability and Testing

| ID | Requirement | Source |
|---|---|---|
| NFR-S-MNT-1 | Coverage gates stay as written: 90% line coverage on `catalog`, `prereq`, `planner`; 70% overall | Q8:A |
| NFR-S-MNT-2 | Property-based tests use Hypothesis 6.x with the `ci` (200 examples, derandomized) and `dev` (50) profiles; failing seeds are kept as regression examples | PBT-09, PBT-08 |
| NFR-S-MNT-3 | Each unit's property list from its Functional Design (for example U3 P-C15-1 to P-C20-5) becomes required tests in that unit's Code Generation plan | PBT-01 |
| NFR-S-MNT-4 | Real-model tests (`-m llm`) run by hand before agent-related stage approvals | technical-environment.md |

## 8. Accuracy Tuning

- **NFR-S-ACC-1** (Q9:A): The avoid-topic cosine threshold (default 0.7) is calibrated once on the evaluation profiles: for 5 sample topics, two members label which of the top 30 matches are about the topic; the threshold with the best agreement goes into `.env.example`, and the result is recorded in `audit.md`. Owner: Erick (evaluation), with Addis (U1 similarity).
- NFR-2.1 to NFR-2.6 apply unchanged.

## 9. Usability

NFR-5 applies unchanged. One addition:
- **NFR-S-USE-1** (Q10:C): The profile form asks for both credit limits, with a short hint ("use your college's or major's limits") and a link to the student's college rules page if the team adds one. No values are prefilled.

## 10. Per-Unit Hooks

| Unit | Unit-specific NFRs to add in its Functional Design |
|---|---|
| U1 Catalog Data | `similarity(text, code)` latency within NFR-S-PERF-3; snapshot rebuild time within NFR-S-AV-3 |
| U2 Prerequisite Engine | NFR-S-PERF-4 |
| U3 Planner | NFR-S-PERF-2, NFR-S-PERF-3 (done: U3 Functional Design approved; credit-table removal applied) |
| U4 Agent and Services | Measured budget from the spike; NFR-S-PERF-1; session cap NFR-S-CAP-1 |
| U5 Web and Evaluation | Health pages; NFR-S-USE-1; timing columns in the evaluation report; NFR-S-ACC-1 calibration |

---

## 11. Extension Compliance

| Rule | Status | Note |
|---|---|---|
| SECURITY-01 to SECURITY-15 | Compliant or carried over | NFR-4 unchanged; additions in section 6. No rule weakened |
| RESILIENCY-01 | Compliant | Criticality from `application-design.md` |
| RESILIENCY-02 | Compliant | Section 3 |
| RESILIENCY-03 | Compliant | Section 4 (commits, CI gate, audit log) |
| RESILIENCY-04 | Compliant (scoped) | No deployment; rollback by `git revert`; `demo` tag (section 4) |
| RESILIENCY-05, 07 | Compliant (scoped) | Local logs and health checks; no hosted monitoring |
| RESILIENCY-06 | Compliant | NFR-S-REL-4 |
| RESILIENCY-08, 09, 11, 12, 13 | N/A | Single local process; no zones, scaling, or stored user data; snapshot is in git |
| RESILIENCY-10 | Compliant | Timeouts, retries, NFR-S-REL-3 |
| RESILIENCY-14 | Deferred | To NFR Design (as planned in `execution-plan.md`) |
| RESILIENCY-15 | Compliant (scoped) | Errors fixed through `git revert` and the AI-DLC workflow, logged in `audit.md` |
| PBT-09 | Compliant | Hypothesis 6.x (section 7) |
| PBT-08 | Compliant | Seeds and derandomized `ci` profile |
| Other PBT rules | N/A at this stage | Applied in Code Generation |
