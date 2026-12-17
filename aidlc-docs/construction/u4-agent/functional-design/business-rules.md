# U4 Agent and Services - Business Rules

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U4 Agent and Services (module `agent`), owner Revanth
**Decisions used**: `u4-agent-functional-design-plan.md` Q1 to Q19, clarifications F1 to F3, Unit 0 spike result (same plan file)
**Entities**: see `domain-entities.md`

Each rule has an ID used by `business-logic-model.md` and the tests.

---

## BR-GOL: Career Goal and Follow-ups (C23, FR-2.1, FR-2.2, Q2:A, F1:A)

| ID | Rule | Source |
|---|---|---|
| BR-GOL-1 | A goal is 3 to 200 characters after trimming; otherwise `ServiceInputError` and no LLM call | NFR-4.3, SEC-P-1 |
| BR-GOL-2 | The goal is normalized (lowercase, punctuation removed, spaces collapsed) and compared with each reviewed career name and alias. A match is **specific** with source `reviewed`, and no LLM call is made | Q2:A |
| BR-GOL-3 | With no match, one structured call (`assess_goal`) returns `specific` (with a career name) or `vague` (2 to 3 questions and 3 suggested careers) | Q2:A |
| BR-GOL-4 | A suggested career the student picks is checked against the reviewed list again (BR-GOL-2) | Q2:A |
| BR-GOL-5 | Follow-up answers are added to the goal context and `assess_goal` runs again. After **3** vague rounds, the goal plus answers is mapped as an AI-generated career with `broad_goal = true`, shown as a note | F1:A |
| BR-GOL-6 | Each answer follows the BR-GOL-1 limit; at most 3 answers are kept | NFR-4.3 |

## BR-SKL: Skill Maps (C23, FR-2.3 to FR-2.5, FR-2.7, Q4:C, F2:A, Q5:A, Q6:A)

| ID | Rule | Source |
|---|---|---|
| BR-SKL-1 | Reviewed careers come from the committed reviewed-mappings JSON. The initial set is health data scientist, AI product manager, machine learning engineer, data analyst, software engineer, quantitative analyst; it is aligned with U5's evaluation-profile careers when that list exists (careers added or dropped, format unchanged) | Q4:C, F2:A |
| BR-SKL-2 | A reviewed mapping is used as stored; the view shows "Reviewed by the team" | FR-2.4 |
| BR-SKL-3 | A non-reviewed career gets one structured call; the view shows "AI-generated" | FR-2.4 |
| BR-SKL-4 | LLM skill lists must have 6 to 12 skills, names 1 to 60 chars, reasons at most 200 chars. Out-of-range output is a failed attempt | FR-2.3, Q6:A |
| BR-SKL-5 | Duplicate skill names (case-insensitive, trimmed) are merged, keeping the first reason. If merging leaves fewer than 6 in LLM output, it is a failed attempt | Q6:A |
| BR-SKL-6 | Student edits (add, remove, reword) may leave 1 to 15 skills with the same name and reason limits; an edit that breaks them is rejected with a text error and the old list is kept | FR-2.5, Q6:A |
| BR-SKL-7 | **Covered**: a skill is covered if any completed or in-progress course is among the top 5 hybrid-search hits for the skill name (student's level range). No LLM call | FR-2.7, Q5:A |
| BR-SKL-8 | After any skill change, `profile.skills` is set to the skill names, and any plan and recommendations stay as they are until the student re-plans | FR-7.4 |
| BR-SKL-9 | The command that drafts a reviewed mapping writes a draft file for a human to review; it never edits the committed JSON itself | B11:A |

## BR-CMP: Career Comparison (C23, FR-2.6, Q7:A)

| ID | Rule |
|---|---|
| BR-CMP-1 | 2 to 3 distinct careers; otherwise `ServiceInputError` |
| BR-CMP-2 | Each career gets a skill map by BR-GOL-2 then BR-SKL-2 or BR-SKL-3 (no follow-up rounds in comparison; a vague career gets an AI-generated map with `broad_goal = true`) |
| BR-CMP-3 | A skill is "shared" if its normalized name appears in 2 or more maps; otherwise it is "only in" its career. Computed in code |
| BR-CMP-4 | No plan, recommendations, or session profile change is made by a comparison. Picking a career then runs BR-GOL from that career |

## BR-PLN: First Plan (C26 fixed nodes, FR-6.2, FR-6.3, RP-3, F3:A)

| ID | Rule | Source |
|---|---|---|
| BR-PLN-1 | `create_plan` needs a profile and at least 1 skill; otherwise `StateError` | — |
| BR-PLN-2 | Search runs once per skill: hybrid search, top 10, filtered to the student's level range (FR-3.7: undergraduates 1000 to 4000, master's 5000 and above) | FR-3.5, FR-3.7 |
| BR-PLN-3 | Ranking is U3's `rank_candidates` with the chain adapter and `AVOID_SIMILARITY_THRESHOLD` from settings | U3 D8 |
| BR-PLN-4 | **Code picks the courses** (F3:A). Walk the ranked list in order, skipping `placeable = false` and courses with `overlaps_with` set. Each course comes as a bundle with its missing prerequisite chain (when `Not met`) and its untaken corequisites; a bundle with any code not in the catalog is skipped. Stop when picked plus fixed credits reach the **middle of the credit range** summed over the placeable terms (`(credit_min + credit_max) x terms / 2`), or after 5 picked courses per placeable term (at most 20), or at the end of the list. Never exceed the sum of `credit_max`. Past the total target, keep picking while fall or spring terms lack courses offered in that kind of term, taking only courses that help the short kind and staying below the midpoint between the target and the maximum. Courses offered in only one kind of term never exceed that kind's total `credit_max`. *Changed 2026-12-17 (Build and Test, live run; Timothy: "make both changes"): the 15-course cap left every 12-credit, 4-term evaluation profile 1 to 2 credits above the minimum, and spring-heavy rankings starved fall terms; 0 of 10 profiles planned. Approved by Revanth 2026-12-17.* *Changed 2026-12-16 (Revanth: "fix it then"): corequisites added and the stop point moved from the sum of minimums to the middle of the range, because Code Generation testing showed both caused frequent avoidable conflicts* | FR-6.2, F3:A |
| BR-PLN-5 | **The LLM assigns terms only** (F3:A): input is each picked course with credits, offering terms, and prerequisite codes, plus placeable terms, blocked terms, credit range, and fixed courses. Output is `TermAssignment`. Fixed courses are added by code in their pinned terms whatever the LLM says (BR-PIN-2) | FR-6.3 |
| BR-PLN-6 | Assigned codes not in `picked` are dropped (grounding plus set membership; fabrication events logged). Picked courses missing from the output are put in the first placeable term so the validator and Fixer see them | FR-4.5 |
| BR-PLN-7 | Validator, then up to `PLACEMENT_RETRIES` (default 2) more proposals, each given the violation details as text; then U3's `fix_plan` with `rank_order` = ranked order. Only a plan with no violations or a `PlanConflict` leaves the graph | RP-3, FR-6.7 |
| BR-PLN-8 | **Explanations**: one structured call for all placed courses (F3:A). Each text at most 400 chars and must contain at least one of the course's mapped skill names (case-insensitive). Codes in the text are grounded (unknown codes removed). A missing or failing text is replaced by a template sentence from the course's skills, verdict, and offering status. A non-fixed course with no mapped skill (a prerequisite or corequisite added to a bundle, BR-PLN-4) is not a recommendation: it is left out of the LLM call and explained by code as the prerequisite or corequisite for the planned course whose rule names it, with its verdict. *Changed 2026-12-17 (Build and Test, live run; Timothy: "Metric + explanation"): bundle members got the generic template, which names no skill, and were counted as unexplained recommendations under NFR-2.4. Owner Revanth to review.* | FR-4.2, NFR-2.4, F3:A |
| BR-PLN-9 | An explanation call failure after retries does not fail the plan: every course gets its template sentence (degraded, logged) | RP-4 |
| BR-PLN-10 | The returned `PlanView` uses `annotate_plan` output (verdicts and offering warnings) and always carries the advisory notice flag | FR-6.4, US-9.1 |
| BR-PLN-11 | **Re-pick when courses cannot be placed.** If the Fixer returns a conflict that lists unplaced courses other than the student's fixed ones, exclude those courses, pick again from the ranked list (BR-PLN-4, skipping excluded courses and any bundle that needs one), keep previously picked courses in their proposed terms, start new picks in the first placeable term, and repair again; up to `REPICK_ROUNDS` (3) times, with no further LLM call. Picking also skips bundles where any course overlaps a taken course. *Added 2026-12-17 (Build and Test, second live rerun; Timothy: "make both changes"): P2, P6, P9, P10 failed because one or two picked courses could not be placed, and P10's picker added STSCI 2150, which the taken BTRY 3010 forbids. Approved by Revanth 2026-12-17.* | FR-6.2, FR-7.4 |

## BR-CON: Conflict and Relax (FR-6.6, Q10:A)

| ID | Rule |
|---|---|
| BR-CON-1 | A `PlanConflict` from the Fixer is stored in the session and shown as a `ConflictView` with U3's `options` |
| BR-CON-2 | `resolve_conflict` accepts only one of the stored options; anything else is `ServiceInputError` |
| BR-CON-3 | The choice is applied to copies: `credit_range` sets the new min and max on the profile copy; `number_of_courses` removes the named courses from `picked`; `add_semester` moves `graduation_term` to U3's `extension_term`; `move_fixed_course` unpins the named course |
| BR-CON-4 | The flow re-enters at the term-assignment node with the same `picked` list (minus removed courses) and a fresh attempt count |
| BR-CON-5 | The profile copy replaces the session profile only if a valid plan results; a new conflict is returned with the session profile unchanged |

## BR-REV: Chat Revision (C25, C26 agent node, FR-7, Q11 to Q14)

| ID | Rule | Source |
|---|---|---|
| BR-REV-1 | Chat text is 1 to 2,000 characters (rate limit is U5's); otherwise `ServiceInputError` with no LLM call | NFR-4.3, NFR-4.9 |
| BR-REV-2 | **Start over** is detected two ways (Q14:C): a code check for an explicit phrase ("start over", "start from scratch", "replan from scratch", "full re-plan", "redo the whole plan"), checked before the agent runs; or the agent calling `request_replan`. Either re-runs the first plan with the same profile and skills | FR-7.5 |
| BR-REV-3 | The agent may call read tools any number of times within `recursion_limit = 25`. Tools are read-only | B3:A, LLM06 |
| BR-REV-4 | **One proposal per message** (Q13:B). If the agent returns more than one proposal, none is applied and the answer asks the student to make one change at a time | Q13:B |
| BR-REV-5 | **Explicit profile change** (Q12:A): a `ProfileChange` proposal must carry a `quote` that appears in the student's message (case- and whitespace-insensitive) and that contains a keyword for the changed field (keyword table in `business-logic-model.md` section 7). If not, it is stored as `pending_profile_change` and the student is asked to confirm | FR-7.3 |
| BR-REV-6 | A `PlanChange` is applied with U3's `apply_plan_change` to a copy; the copy is validated; if it fails, `fix_plan` runs with `protected` from the edit result; a conflict is explained and the old plan is kept | FR-7.1, FR-7.4 |
| BR-REV-7 | A `ProfileChange` is applied with U3's `apply_profile_change`; if a plan exists it is re-validated under the new profile and fixed as in BR-REV-6. A conflict keeps both the old profile and the old plan | FR-7.3, FR-7.4 |
| BR-REV-8 | A "why" question returns an answer only; the plan does not change (no proposal is applied) | US-7.2 |
| BR-REV-9 | Every answer text passes grounding before display; removed codes are logged as fabrication events | FR-4.5, NFR-4.8 |
| BR-REV-10 | Earlier student choices survive later revisions because each edit starts from the current plan and pins (U3 BR-EDT) | FR-7.6 |

## BR-ING: Ingestion Parser (C24, FR-5.2, Q15:A)

| ID | Rule |
|---|---|
| BR-ING-1 | Two independent structured calls on the same prompt, thinking on, temperature 0.7, different seeds |
| BR-ING-2 | Both `Rule` results go to U2's Parse Checks unchanged; U4 does not decide `verified` |
| BR-ING-3 | If either call fails after retries, the text is left for U2 to store as unverified (U4 returns the failure; no guess) |

## BR-GW: LLM Gateway, Prompts, and Resilience (C21, C22, LC-1 to LC-6)

| ID | Rule | Source |
|---|---|---|
| BR-GW-1 | Every call: 60 s timeout per attempt, 3 attempts with backoff; invalid structured output is a failed attempt | RP-1 |
| BR-GW-2 | One circuit breaker per model endpoint: opens after 3 consecutive failed calls, half-open after 30 s | RP-2 |
| BR-GW-3 | At most `LLM_MAX_CONCURRENCY` (2) calls at once; waiting counts toward the call's timeout | SP-3 |
| BR-GW-4 | Interactive calls send thinking off; ingestion calls send thinking on. With Ollama's OpenAI-compatible API, "off" is sent as `reasoning_effort: none` (verified in the Unit 0 spike) | Settings, spike |
| BR-GW-5 | Every request sets `keep_alive` to `OLLAMA_KEEP_ALIVE` (30m); one warm-up call at startup (LC-6) | PP-2 |
| BR-GW-6 | Logs record event name, model, duration, attempt count, and outcome only. No prompt, response, or student text | NFR-4.2 |
| BR-GW-7 | Prompts are versioned text files loaded by name and version. Student and catalog text are inserted only inside data delimiters, with delimiter sequences inside the text escaped so they cannot close the block | SEC-P-2, LLM01 |

## BR-SVC: Service Rules (C27, Q16:A, Q17:A)

| ID | Rule |
|---|---|
| BR-SVC-1 | Each method works on a copy of `SessionState` and returns the new state with its view only on success. On any error, the caller's state is unchanged (Q17:A) |
| BR-SVC-2 | Services never write student data to disk or logs (FR-1.7, NFR-4.2) |
| BR-SVC-3 | Every LLM-derived course code passes grounding, and every plan passes the validator, inside the service, so no caller can skip them (services.md) |
| BR-SVC-4 | `confirm_prerequisites` and `get_checklist` use U2's checklist builder through its port; with a plan present, confirmed items go through `apply_profile_change` and re-validation (Flow 3) |
| BR-SVC-5 | `HealthService.deep` reports model reachability, breaker state, warm-up state, and the U1 checks through their ports; `startup_check` raises on an embedding-model mismatch |
