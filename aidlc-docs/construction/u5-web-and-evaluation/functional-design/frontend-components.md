# U5 Frontend Components

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U5 Web and Evaluation

## Architecture

The UI is server-rendered FastAPI with Jinja2 templates and HTMX fragments. No hand-written JavaScript or CDN assets are used.

## Full Pages

| Component | Route intent | Purpose |
|---|---|---|
| `profile_page.html` | `/profile` | Academic profile and course list |
| `career_page.html` | `/career` | Career goal, mapping, skill editing, comparison |
| `plan_page.html` | `/plan` | Recommendations, plan by term, checklist links |
| `chat_page.html` | `/chat` | Revision and explanation messages |
| `health_page.html` | `/health/deep` | Deep health diagnostics |
| `evaluation_page.html` | `/evaluation` | Evaluation review and report status |

The exact route names must remain kebab-case and be decided without adding public JSON APIs.

## HTMX Fragments

| Fragment | Purpose |
|---|---|
| `partials/profile-errors.html` | Field errors while preserving input |
| `partials/course-list.html` | Normalized and unknown course codes |
| `partials/checklist.html` | Course code and clause checkboxes |
| `partials/confirmed-prerequisites.html` | Review/removal list |
| `partials/skills.html` | Editable skills and covered labels |
| `partials/career-comparison.html` | 2-to-3 career comparison |
| `partials/plan.html` | Validated plan and advisory notice |
| `partials/recommendations.html` | Ranked course cards |
| `partials/chat.html` | Grounded chat answer and plan changes |
| `partials/conflict.html` | Constraint relaxation choices |
| `partials/error.html` | Safe generic error |
| `partials/health.html` | Text status and fix-it hint |

## Shared UI Rules

- Visible labels on every field.
- Stable `data-testid` values on interactive elements.
- Keyboard-operable checkboxes, buttons, links, and HTMX controls.
- Visible focus indicators and logical focus order.
- `aria-live="polite"` on chat and plan update regions.
- Error text is associated with the relevant field.
- Status labels include text and are not color-only.
- No inline CSS or JavaScript.
- HTMX is vendored in `static/vendor/`.
- Jinja2 autoescaping is enabled.

## Profile Component States

- Empty profile
- Valid profile
- Invalid credit range
- Unknown course codes
- In-progress courses
- Fixed courses
- Unavailable terms
- Prerequisite checklist open
- Confirmed items review

## Plan Component States

- First plan loading
- Valid plan
- No fit/conflict
- Offering uncertain
- Prerequisite not met
- Prerequisite needs review
- Prerequisite met by student confirmation
- Model unavailable
- Busy session

## Evaluation Review Component

- Profile list
- Prerequisite case list
- Original prerequisite text
- Expected verdict
- Corrected verdict
- Reviewer name
- Reviewed/unreviewed badge
- Report summary and dated report link
