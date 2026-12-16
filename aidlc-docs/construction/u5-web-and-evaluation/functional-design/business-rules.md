# U5 Business Rules

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U5 Web and Evaluation

## BR-U5-1: Route Validation

- Every route form uses a Pydantic model with `extra="forbid"`.
- Course codes are normalized before service calls.
- Free text is limited and escaped before rendering.
- Chat text is capped at 2,000 characters.
- Request bodies are capped at 64 KB.
- Invalid input gets a field-specific text error and preserves entered values.

## BR-U5-2: POST Protection

- Every POST carries a CSRF token.
- Chat requests are limited to 10 per minute per session.
- A busy-session request returns "Still working on your last request".
- Security headers are present on every HTML response.

## BR-U5-3: Session Privacy

- No name, NetID, email, profile, chat text, or plan is written to disk.
- Session IDs use `secrets.token_urlsafe(32)`.
- Cookies are `HttpOnly`, `SameSite=Strict`, and `Path=/`.
- Logs contain timestamps, request IDs, event names, counts, durations, error types, and modules.
- Logs never contain student profile content or model API keys.

## BR-U5-4: Plan Rendering

- U5 never renders an unvalidated plan.
- Every plan view shows the advisory notice.
- Every course listing includes an official Class Roster link.
- Verdicts and offering warnings use text labels, not only color.
- Fixed courses are visibly marked.
- Blocked terms are shown in text and not only by color.

## BR-U5-5: Checklist Rendering

- Course code items and non-course clause items are separate.
- Clause item text is exact catalog text.
- Course codes outside the loaded catalog show a text warning.
- Confirmed course codes are grouped in the profile review list.
- Course-scoped clauses are grouped by course.
- Ticking or removing an item does not delay or rebuild the first plan.

## BR-U5-6: Error Rendering

- LLM failures return the generic error fragment.
- The route keeps profile and plan state unchanged.
- No exception type or stack trace is shown to the student.
- Model unreachable and warm-up states include a fix-it hint.
- If the breaker is open, plan viewing and deterministic form edits remain available.

## BR-U5-7: Evaluation

- A prerequisite case with no reviewer is flagged in the report.
- A profile or case uses only courses in the eight core subjects.
- A fabricated course count above zero fails the zero-fabrication metric.
- Verdict agreement is computed against reviewed expected verdicts.
- A plan that fails validation is counted as invalid.
- Explanation coverage requires a mapped skill and prerequisite status.
- The report includes the model and median first-plan time.
- The runner exits with a report even when individual profile metrics fail.

## BR-U5-8: Export

- Export is implemented last.
- Export is streamed and is never copied to disk.
- The filename contains the export date.
- The file includes skills, terms, course explanations, prerequisite verdicts, confirmed prerequisites, the advisory notice, and official links.
