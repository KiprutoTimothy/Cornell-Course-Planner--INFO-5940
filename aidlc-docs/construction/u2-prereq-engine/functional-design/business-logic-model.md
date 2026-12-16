# U2 Prerequisite Engine - Business Logic Model

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U2 Prerequisite Engine, owner Carey
**Date**: 2026-12-16

---

## 1. Where U2 Runs

| Flow (`services.md`) | U2 step | Caller |
|---|---|---|
| Flow 4, ingestion (offline) | `parse_pattern`; if no result, U4's Ingestion Parser makes two LLM parses and `check_llm_parse` decides `verified` | `scripts/ingest_roster.py` (U1) |
| Flow 1, first plan | `evaluate` per candidate and per placed course; `build_chain` for ranking (U3 BR-RNK-3) | U3 validator and ranker, U4 graph |
| Flow 2, revision | `evaluate` again for affected courses (FR-7.4) | U3 editor and validator |
| Flow 3, checklist (CR-1) | `build_checklist`; after confirmation, `evaluate` again for affected courses | U4 `ProfileService` |
| Chain view (US-5.3) | `build_chain` | U4 `PlanningService.prerequisite_chain` |

```mermaid
flowchart LR
    T["Prerequisite text"] --> P{"parse_pattern"}
    P -->|"rule"| S["StoredRule, method pattern, verified"]
    P -->|"no result"| L["Ingestion Parser (U4): two LLM parses"]
    L --> C{"check_llm_parse"}
    C -->|"all checks pass"| SV["StoredRule, method llm, verified"]
    C -->|"any check fails"| SU["StoredRule, method llm, unverified"]
    S --> E["evaluate, build_chain, build_checklist"]
    SV --> E
    SU --> E
```

**Text alternative**: Prerequisite text first goes to the pattern parser. If it returns a rule, the rule is stored as a verified pattern rule. If not, U4 makes two LLM parses and the parse checks decide whether the stored LLM rule is verified or unverified. Every stored rule is then used by the evaluator, the chain builder, and the checklist builder.

---

## 2. `parse_pattern(text)` (C10)

1. Reject text that is empty or over 1,000 characters (BR-PAT-10).
2. Remove one leading label; reject a second label (BR-PAT-1). Remove one final period; reject any other period (BR-PAT-2).
3. **Scan** left to right into tokens: `CODE`, `NUM`, `POI`, `EQUIV`, `AND`, `OR`, `COMMA` (comma or semicolon), `SLASH`, `LPAREN`, `RPAREN`. Whitespace is skipped; anything else rejects the text (BR-PAT-3). A `NUM` becomes a `CODE` with the last subject only when the previous token is `OR`, `AND`, `COMMA`, or `SLASH`; otherwise reject (BR-COD-2).
4. **Parse** by recursive descent, one function per binding level (BR-PAT-4):
   - `list := segment (COMMA segment)*`, where a segment may start with `AND` or `OR`
   - `or := and (OR and)*`
   - `and := slash (AND slash)*`
   - `slash := atom (SLASH atom)*`
   - `atom := CODE | POI | EQUIV | LPAREN list RPAREN`
5. **Combine segments**: serial list if BR-PAT-6 applies; else fold left, a leading `OR` or `AND` choosing the joiner and a plain comma meaning AND (BR-PAT-5).
6. **Track joiners** per parenthesis level: a level that used both an AND-joiner (word or comma) and an OR-joiner (word) sets `assumption_used` (BR-PAT-7). Serial lists and `/` add nothing.
7. Every token must be consumed and every parenthesis closed; else reject.
8. `simplify`, then `assign_clause_ids`; return the rule and, if `assumption_used`, the note from BR-PAT-8.

## 3. `check_llm_parse(text, first, second, known_subjects, catalog_has)` (C11)

1. `codes = codes_in_rule(first)`; `text_codes = codes_in_text(text)`.
2. Run BR-CHK-1 to BR-CHK-6 in order; collect the names of failed checks.
3. `rule = assign_clause_ids(simplify(first))`.
4. Return `ParseCheckResult(verified=not failed, failed_checks=failed, rule=rule)`.

## 4. `evaluate(rule, taken, original_text, verified, confirmed_clauses, assumptions)` (C12)

The seeded algorithm (technical environment Example 2) is kept. Changes in this stage: the optional `assumptions` argument and `Verdict.assumptions` (Q8:A), reasons listed once each (BR-EVL-8), and `evaluate_stored(stored, taken, confirmed_clauses)` as a one-call form. Recursion follows BR-EVL-4 to BR-EVL-7; each node returns (status, missing, reasons, confirmed).

## 5. `build_chain(target, taken, rule_for, max_depth=6)` (C13)

1. `visit(course, path, depth)` returns a tree node and the course's option list:
   - taken: node `taken=True`, options `[empty]`
   - on path: node `note=cycle`, options `[{course}]`, set `has_cycle`
   - `depth > max_depth` or node cap reached: node `note=depth_limit` or `node_limit`, options `[{course}]`, set `truncated`
   - no rule, or a rule that names nothing: `note=no_rule`, options `[{course}]`
   - unverified: the rule's tree is shown (`note=unverified`) but not followed; options `[{course}]`
   - otherwise: `requirement, opts = visit_rule(rule, course, path + course, depth + 1)`; options = each option plus `course`
2. `visit_rule`: a `CourseReq` visits the course; a `ReviewFlag` gives options `[clauses {(owner, clause_id)}]`; `AllOf` combines one option per item (product, unions); `AnyOf` concatenates. After each step, options are pruned: duplicates and supersets dropped, sorted by the BR-CHN-5 key, cut to 64 (BR-CHN-4).
3. The root is visited like any course, except that its own code is not added to its options.
4. The best option is the first after sorting. `missing_courses` = its courses minus the target; `clauses_on_path` = its clauses.
5. A final pass sets `on_path` on every course node whose code is in `missing_courses` and every clause node whose (course, clause ID) is in `clauses_on_path`.

Why options rather than a greedy pick: `AllOf(AnyOf(A, B), AnyOf(B, C))` needs only B, but a per-group pick takes A and B. Keeping minimal options finds the true smallest set (property P-C13-4 checks this against brute force).

## 6. `build_checklist(stored, taken, confirmed_clauses, loaded_subjects)` (C14)

1. No rule: empty item list (BR-CKL-5).
2. Unverified: course items from `codes_in_text(original_text)` and the FR-5.7 note (BR-CKL-2).
3. Verified: walk the rule in order. Each new code gives a course item (BR-CKL-3). Each new clause ID gives a clause item whose `context` is the course codes directly inside the same `AnyOf` (BR-CKL-4).

## 7. Error Handling

| Situation | Behavior |
|---|---|
| Text the parser does not fully cover | No result; the text goes to the LLM (BR-ERR-1) |
| Text too long or empty | No result (BR-PAT-10) |
| LLM parse that fails any check | Stored unverified; verdict "Needs review (unverified parse)" (FR-5.7) |
| Cycle or deep chain in catalog data | The walk stops and says why (BR-CHN-7) |
| Course with no stored rule | Treated as no prerequisites (BR-EVL-3) |

## 8. Unit-Specific NFRs

| ID | Requirement | Check |
|---|---|---|
| NFR-S-PERF-4 | `evaluate` for one course under 50 ms | Timing test on a 40-leaf rule |
| NFR-U2-1 | `build_chain` on the fixture catalog under 50 ms per target | Timing test |
| NFR-U2-2 | Parser regular expressions linear time; text capped at 1,000 characters | Code review; timing test on adversarial text |

---

## 9. Testable Properties (PBT-01)

Generators (PBT-07, `tests/support/prereq_strategies.py`): course codes from the 8 core subjects plus PHYS and AEM (realistic numbers 1000 to 6999); clauses from a fixed list of real clause texts; recursive rules up to 12 leaves; acyclic rule catalogs where a course only needs lower-numbered courses; cyclic catalogs for termination checks; taken sets drawn from the catalog. Hypothesis shrinks failing cases and the `ci` profile is derandomized (PBT-08).

| ID | Component | Property | Category |
|---|---|---|---|
| P-C9-1 | C9 | `Rule` and `StoredRule` survive JSON dump and load unchanged | Round-trip |
| P-C9-2 | C9 | `simplify` and `canonical` are idempotent | Idempotence |
| P-C9-3 | C9 | `simplify` and `canonical` keep the verdict (status, missing, student-confirmed) for any taken set and confirmations | Invariant |
| P-C9-4 | C9 | Shuffling the items of any group does not change `canonical` | Commutativity |
| P-C9-5 | C9 | `assign_clause_ids` gives unique IDs that match the clause pattern and never the course pattern; applying it twice changes nothing | Invariant, Idempotence |
| P-C10-1 | C10 | For any rule, `parse_simple(format_rule(rule))` has the same canonical form as the rule, with no assumption note | Round-trip |
| P-C10-2 | C10 | Adding any word outside the grammar to accepted text makes the parser return no result | Invariant |
| P-C10-3 | C10 | For any accepted text, the codes in the rule are exactly `codes_in_text(text)` | Invariant |
| P-C10-4 | C10 | Two unparenthesized groups joined with "and" inside an "or" list always carry the assumption note; the same text fully parenthesized never does | Invariant |
| P-C10-5 | C10 | Arbitrary text never raises | Invariant |
| P-C11-1 | C11 | Two identical parses of `format_rule(rule)`, with every code in the catalog, are verified | Easy verification |
| P-C11-2 | C11 | Dropping a course from the first parse fails `codes_match_text` | Invariant (metamorphic) |
| P-C11-3 | C11 | A second parse with a different canonical form fails `two_parse_agreement`; a shuffled copy never does | Invariant, Commutativity |
| P-C11-4 | C11 | `verified` is true exactly when `failed_checks` is empty | Invariant |
| P-C12-1 | C12 | Having taken every course a rule names never gives Not met | Invariant |
| P-C12-2 | C12 | Missing courses are a subset of the named courses and none is taken | Invariant |
| P-C12-3 | C12 | Adding taken courses never turns Met into Not met | Invariant (monotonic) |
| P-C12-4 | C12 | Confirming clauses never turns Met into Not met or Needs review (CR-1) | Invariant |
| P-C12-5 | C12 | With no confirmed clauses, a verdict is never student-confirmed | Invariant |
| P-C12-6 | C12 | An unverified rule is always Needs review with "unverified parse"; the original text and assumptions are always returned | Invariant |
| P-C12-7 | C12 | The evaluator agrees with a brute-force oracle (truth-table semantics: Met, Not met, Needs review) on status | Oracle |
| P-C13-1 | C13 | `missing_courses` never includes the target or a taken course | Invariant |
| P-C13-2 | C13 | On acyclic catalogs within the depth limit, the target and every missing course are not Not met against taken plus missing | Easy verification |
| P-C13-3 | C13 | On small acyclic catalogs, the number of missing courses equals the brute-force minimum | Oracle |
| P-C13-4 | C13 | Adding taken courses never increases the number of missing courses (acyclic) | Invariant (monotonic) |
| P-C13-5 | C13 | On any catalog, including cyclic ones, `build_chain` returns, and every missing course appears in the tree with `on_path` | Invariant |
| P-C14-1 | C14 | For a verified rule, item IDs are exactly the rule's distinct codes and clause IDs, with no duplicates (technical environment PBT list) | Invariant |
| P-C14-2 | C14 | Course item IDs match the course pattern; clause item IDs never do (U3 D9) | Invariant |
| P-C14-3 | C14 | `satisfied` is true exactly for taken codes and clauses confirmed for this course | Invariant |
| P-C14-4 | C14 | For an unverified rule, the items are exactly `codes_in_text(original_text)` and all are course items | Invariant |
| P-C14-5 | C14 | `outside_catalog` is true exactly when the code's subject is not loaded | Invariant |

PBT-06 (stateful) is N/A: every U2 function is pure; confirmation state lives in U3's profile, which has the stateful test P-C20-5.

### Example-based cases (PBT-10)
| Story | Case |
|---|---|
| US-5.1 | "CS 2110 and (MATH 1920 or MATH 2220)" Met with CS 2110 and MATH 2220; Not met listing CS 2110 with MATH 1920 only |
| US-5.1 | "CS 1110 or CS 1112 and INFO 1300." reads as CS 1110 or (CS 1112 and INFO 1300) and the verdict carries the assumption note |
| US-5.1 | "CS 2110 or permission of instructor" with "permission-of-instructor" confirmed: Met (student-confirmed); with CS 2110 taken as well: Met, not student-confirmed |
| US-5.2 | "INFO 2950 or equivalent, AEM 2100, CS 1110." Needs review with reason "or equivalent" when AEM 2100 and CS 1110 are taken |
| US-5.2 | "Recommended prerequisite for programmers: CS 2110 ..." goes to the LLM; an unverified stored rule gives "Needs review (unverified parse)" whatever is taken |
| US-5.3 | CS 4780 needing CS 2110, MATH 2940, and "or equivalent", for a student with nothing taken: chain marks CS 2110, CS 1110, MATH 2940, MATH 1920 |
| US-5.3 | A cycle (A needs B, B needs A) stops with `has_cycle` |
| US-1.4 | "CS 2110 and a course in linear algebra, or permission of instructor" gives three items: CS 2110, "a course in linear algebra", "permission of instructor" |
| US-1.4 | PHYS 1112 ticked with PHYS not loaded: course item with `outside_catalog`; satisfied once taken |
| US-1.4 | "permission-of-instructor" confirmed for one course does not satisfy the same clause in another course |
| US-10.1 | Two agreeing LLM parses pass; a parse that drops a code, invents a code, misses "permission", or disagrees with the second parse is unverified with the right check name |

---

## 10. Extension Compliance

| Extension | Rule | Status | Notes |
|---|---|---|---|
| Security | SECURITY-05 input validation | Compliant | 1,000-character text limit; code and clause ID patterns; Pydantic models for all outputs |
| Security | Others (headers, auth, secrets, logging) | N/A | No routes, storage, secrets, or logging in U2 |
| Resiliency | RESILIENCY-01 criticality | Compliant | Critical component per Application Design; pure functions with no external calls, so no timeouts or retries are needed |
| Resiliency | Failure handling | Compliant | Unparseable text goes to the LLM path; failed checks give unverified rules shown as Needs review; cycles and deep chains stop safely (section 7) |
| PBT | PBT-01 | Compliant | Section 9 lists properties for C9 to C14 with categories |
| PBT | PBT-02 to PBT-10 | Carried forward | Enforced in Code Generation; PBT-06 N/A (pure functions) |

No blocking findings.
