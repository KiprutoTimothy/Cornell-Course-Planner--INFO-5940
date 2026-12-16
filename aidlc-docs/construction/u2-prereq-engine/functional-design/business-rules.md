# U2 Prerequisite Engine - Business Rules

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U2 Prerequisite Engine, owner Carey
**Date**: 2026-12-16

Rule IDs are referenced from code comments and tests.

---

## BR-COD: Course Codes in Text (C10, C11, C14)

| ID | Rule |
|---|---|
| BR-COD-1 | A course code in text is 2 to 5 capital letters, an optional space, and 4 digits ("CS 2110", "CS2110"). It is stored as `SUBJ NNNN` |
| BR-COD-2 | A bare 4-digit number takes the subject of the previous code only when it directly follows "or", "and", ",", ";", or "/" ("MATH 1110 or 1910" names MATH 1110 and MATH 1910). A number after any other word is not a course ("Fall 2025") |
| BR-COD-3 | Codes found in text are listed in order of first appearance, without duplicates. The same function is used by the parser, the parse checks, and the unverified checklist, so the three always agree |

## BR-PAT: Pattern Parser (C10, FR-5.2, FR-5.6, Q1:A, Q2:A, Q9:A)

| ID | Rule |
|---|---|
| BR-PAT-1 | One leading label is removed: "Prerequisite:", "Prerequisites:", "Corequisite:", "Corequisites:", "Prerequisite or corequisite:" (any case). If "prerequisite" or "corequisite" appears again, the text goes to the LLM |
| BR-PAT-2 | One final period is removed. Any other period means more than one sentence, and the text goes to the LLM |
| BR-PAT-3 | Accepted tokens: course codes (BR-COD), "and", "or", ",", ";", "(", ")", "/", permission of instructor in its usual wordings ("permission of instructor", "permission of the instructor", "instructor permission", "instructor's permission", "consent of instructor", "consent of the instructor"), and "equivalent" with optional "its", "an", or "the" before it. Any other word or symbol: the text goes to the LLM |
| BR-PAT-4 | Binding, tightest first: "/" (cross-listed codes, an "or"), then "and", then "or", then "," and ";" (FR-5.6). Parentheses group explicitly |
| BR-PAT-5 | Comma and semicolon groups are joined with AND (FR-5.6). A group that starts with "or" or "and" joins everything before it with that word ("CS 2110 and MATH 2940, or permission of instructor") |
| BR-PAT-6 | Serial list (Q2:A): when every group before the last is one course or clause and the last group is "or X" or "and X" with X one course or clause, the whole text is one list joined by that word ("CS 1110, CS 1112, or CS 1133" is any one of the three) |
| BR-PAT-7 | An assumption is noted when, inside one pair of parentheses (or at top level), the text combines with both an AND (the word "and", or a comma or semicolon joining groups) and an OR (the word "or"). Serial lists and "/" never cause an assumption. Fully parenthesized text never does |
| BR-PAT-8 | The assumption note is fixed text: `Default reading used: commas and semicolons separate required groups, and "and" binds tighter than "or" (FR-5.6). Read as: <format_rule(rule)>` |
| BR-PAT-9 | The result is simplified (C9 `simplify`) and clause IDs are assigned (BR-CLA). A pattern rule is stored with `verified=True`, `method="pattern"` |
| BR-PAT-10 | Text longer than 1,000 characters, empty text, or a group with nothing in it goes to the LLM (input limit, SECURITY-05) |

## BR-CLA: Clauses and Clause IDs (C9, CR-1, Q3:A, Q10:A)

| ID | Rule |
|---|---|
| BR-CLA-1 | A clause's `reason` is its exact catalog text, trimmed. A pattern "or equivalent" clause keeps the "or": its reason is "or equivalent" |
| BR-CLA-2 | `clause_key` = reason lowercased, characters other than letters, digits, and spaces removed, a leading "or" and the words "a", "an", "the", "its" dropped, spaces collapsed. Two clauses with the same key mean the same thing |
| BR-CLA-3 | `ClauseId` = the reason's words lowercased and joined with "-", letters and digits only, cut to 48 characters at a word boundary; "clause" when nothing is left. The second and later uses of the same ID in one rule get "-2", "-3", in text order |
| BR-CLA-4 | A clause ID never matches the course-code pattern (it has no capitals). Confirmations are stored per course (FR-1.9.4), so the same ID in another course's rule is a different confirmation |

## BR-CHK: Parse Checks (C11, FR-5.3, Q4:A, Q5:A)

| ID | Check name | Passes when |
|---|---|---|
| BR-CHK-1 | `code_format` | Every `CourseReq.code` in the first parse matches the course-code pattern |
| BR-CHK-2 | `codes_match_text` | The codes in the first parse are exactly the codes found in the text (BR-COD-3): none missing, none added (FR-5.3 a) |
| BR-CHK-3 | `codes_in_catalog` | Every code whose subject is loaded exists in the catalog. Codes from other subjects are not checked (FR-5.3 b, Q4:A) |
| BR-CHK-4 | `keyword_flags` | For each keyword in the text ("equivalent", "permission", "consent", "recommended"), some clause in the first parse contains that keyword (FR-5.3 c) |
| BR-CHK-5 | `grouping` | If the text has the word "or", the parse has an "any" group; if it has the word "and" or a semicolon, and the parse names two or more items, it has an "all" group (FR-5.3 c) |
| BR-CHK-6 | `two_parse_agreement` | `canonical(first)` and `canonical(second)` are equal, comparing clauses by `clause_key` (FR-5.3 d) |
| BR-CHK-7 | A rule is verified only when all six pass. Failed check names are returned in the order above |
| BR-CHK-8 | The stored rule is the first parse, simplified, with clause IDs assigned (BR-CLA). An LLM-made clause ID is always replaced |

## BR-EVL: Evaluator (C12, FR-5.4, FR-5.5, FR-5.7, FR-5.8, FR-5.11)

| ID | Rule |
|---|---|
| BR-EVL-1 | Taken set = completed, in-progress, codes confirmed in any checklist, and, inside a plan, courses in earlier terms. U3 builds it; U2 only reads it |
| BR-EVL-2 | Unverified rule: always Needs review with reason "unverified parse", whatever the student has done or confirmed (FR-5.7) |
| BR-EVL-3 | No rule: Met |
| BR-EVL-4 | `CourseReq`: Met if taken, else Not met with that code missing |
| BR-EVL-5 | `ReviewFlag`: Met (student-confirmed) if its clause ID is confirmed for this course; else Needs review with the clause text as reason (FR-5.5) |
| BR-EVL-6 | `AllOf`: Not met if any item is Not met (missing = union); else Needs review if any item is; else Met. Student-confirmed if any item's Met relied on a confirmation |
| BR-EVL-7 | `AnyOf`: Met if any item is Met; student-confirmed only if every Met item relied on a confirmation (a course branch is preferred). Else Needs review if any item is. Else Not met with the smallest missing set; ties by sorted codes (deterministic) |
| BR-EVL-8 | Every verdict carries the original text (FR-5.8) and the stored rule's assumption notes (FR-5.6, Q8:A). Reasons are listed once each, in text order |
| BR-EVL-9 | Same inputs, same verdict. No I/O, no clock, no randomness, no LLM |
| BR-EVL-10 | One evaluation takes under 50 ms (NFR-S-PERF-4) |

## BR-CHN: Chain Builder (C13, FR-5.9, US-5.3, Q6:A, Q7:A)

| ID | Rule |
|---|---|
| BR-CHN-1 | The tree starts at the target and follows each course's prerequisite rule (`rule_for`). It mirrors the rule: groups stay groups, clauses stay clauses |
| BR-CHN-2 | The walk stops at a taken course, a course with no rule (`no_rule`), an unverified rule (`unverified`; its named courses are shown but not followed or counted), a course already on the current path (`cycle`), depth beyond `max_depth` (`depth_limit`, default 6), or after 400 nodes (`node_limit`) |
| BR-CHN-3 | Cost of an option = the set of courses not taken that it needs plus the clauses it relies on. A course not taken costs itself plus the cheapest option of its own rule. A clause costs no course (U3 BR-RNK-3) |
| BR-CHN-4 | `AllOf` options combine one option from each item; `AnyOf` options are the union of its items' options. Options that contain another option are dropped. At most 64 options are kept per node, the cheapest first; if any are cut, `truncated` is set |
| BR-CHN-5 | The marked path is the option with the fewest courses, then the fewest clauses, then the course codes A to Z, then the clauses A to Z |
| BR-CHN-6 | `missing_courses` = the marked path's courses, without the target. It never contains a taken course. Courses and clauses on the marked path have `on_path=True` everywhere they appear in the tree |
| BR-CHN-7 | A course at a cycle, the depth limit, or the node cap counts as itself only, and `has_cycle` or `truncated` is set so the UI can say why the chain stops there |
| BR-CHN-8 | A taken target gives an empty chain: a taken root and no missing courses |

## BR-CKL: Checklist Builder (C14, FR-1.9.2, FR-1.9.3, FR-5.7, Q10:A)

| ID | Rule |
|---|---|
| BR-CKL-1 | Verified rule: one item per distinct course code and one item per distinct clause ID in the rule, in text order (FR-1.9.2) |
| BR-CKL-2 | Unverified rule: one course item per code found in the original text (BR-COD-3), no clause items, and the note "Needs review (unverified parse). Checking these courses adds them to your completed courses, but this course's verdict stays Needs review because its rule could not be checked automatically." (FR-5.7) |
| BR-CKL-3 | Course item: `item_id` and `label` are the code; `satisfied` when the code is taken; `outside_catalog` when its subject is not loaded (C2:A) |
| BR-CKL-4 | Clause item: `item_id` is the clause ID, `label` the exact clause text, `context` the course codes in the same "or" group; `satisfied` when the clause ID is confirmed for this course (FR-1.9.4) |
| BR-CKL-5 | No rule: an empty checklist |
| BR-CKL-6 | Item IDs are unique within a checklist. A course item ID always matches the course-code pattern; a clause item ID never does (U3 D9) |

## BR-ERR: Errors and Limits

| ID | Rule |
|---|---|
| BR-ERR-1 | The parser never raises on text: any text it does not fully understand returns no result and goes to the LLM |
| BR-ERR-2 | The parse checks never raise on a well-formed `Rule`; a failed check is a result, not an error |
| BR-ERR-3 | The evaluator, chain builder, and checklist builder raise only on programming errors (wrong types), never on catalog content. Missing rules mean "no prerequisites" |
| BR-ERR-4 | All regular expressions run in linear time on the 1,000-character limit (no nested repetition), so catalog text cannot slow ingestion down |
