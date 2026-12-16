# U5 Domain Entities

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U5 Web and Evaluation

## SessionState

The server-side session is the aggregate root for all student-facing state.

| Field | Purpose |
|---|---|
| `session_id` | Random 256-bit key used to isolate student state |
| `csrf_token` | Secret token required for every POST |
| `profile` | `StudentProfile` from U3 |
| `skills` | Current career skill list |
| `plan` | Latest validated `Plan`, if one exists |
| `career_goal` | Active career goal and mapping source |
| `career_comparison` | Optional 2-to-3 career comparison |
| `skill_cache` | Session-local cached skill map |
| `avoid_topic_embeddings` | Session-local avoided-topic vectors |
| `last_active_at` | Idle timeout and eviction ordering |
| `in_flight` | Per-session lock state |

Session data is never written to disk. A restart clears sessions.

## UI View Models

U5 does not duplicate the deterministic domain models. It receives Pydantic-backed view models from U4 services.

| Entity | Purpose |
|---|---|
| `ProfileView` | Profile form values and validation results |
| `CoursesView` | Completed, in-progress, unknown, and normalized course codes |
| `ConstraintsView` | Fixed courses, unavailable terms, interests, and avoided topics |
| `ChecklistView` | Course code and clause checklist items |
| `ConfirmedView` | Confirmed course codes and course-scoped clauses |
| `GoalView` | Skills, source label, or guided follow-up question |
| `SkillsView` | Editable skill list |
| `ComparisonView` | 2-to-3 career skill lists |
| `PlanView` | Terms, courses, verdicts, offering warnings, and advisory notice |
| `ConflictView` | Relaxation choices and conflict explanation |
| `ChainView` | Prerequisite chain |
| `RevisionView` | Changed plan and explanation |

## Evaluation Entities

| Entity | Purpose |
|---|---|
| `EvaluationProfile` | One of 10 evaluation personas and its profile inputs |
| `PrerequisiteCase` | Original prerequisite text, input history, expected verdict, and reviewer |
| `EvaluationResult` | Per-profile and per-case metrics |
| `EvaluationReport` | Dated report with fabrication count, verdict agreement, plan validity, explanation coverage, and median first-plan time |

## Relationships

```text
SessionState
  has one StudentProfile
  has zero or one Plan
  has one or more CourseChecklists
  has one CareerSelection
  is owned by one cookie session ID

EvaluationProfile
  is one of 10 fixtures
  produces one or more EvaluationResults

PrerequisiteCase
  belongs to the 40-case evaluation set
  has zero or one reviewer

EvaluationReport
  aggregates EvaluationResults
  records evaluation date and laptop/model configuration
```
