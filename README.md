# Cornell AI Course Planning Agent

**INFO 5940 Final Project · Team of 5**

A local web app that helps Cornell students choose courses based on the career they want. A student types a career goal in plain language and lists the courses they have completed. The agent then:

1. maps the goal to concrete skills
2. searches the Cornell course catalog for courses that teach those skills
3. checks each course's prerequisites against the student's history
4. lays the courses out across the student's remaining semesters

Every recommendation comes with a short explanation, its prerequisite status, and a link to the official Class Roster listing. Students can revise the plan in chat and export it as Markdown for their advisor.

> **Advisory only.** This tool does not check graduation requirements and is not an official degree audit. Always confirm your plan with your academic advisor.

---

## Team

| Name | NetID | Construction unit |
|---|---|---|
| Timothy Kipruto | tkk24 | U3 Planner; AI-DLC workflow lead |
| Addis Sahle | as3734 | U1 Catalog Data |
| Carey Manwa | com34 | U2 Prerequisite Engine |
| Venkata Sai Revanth Damisetty | vd259 | U4 Agent and Services |
| Erick Muriungi | ekm82 | U5 Web and Evaluation |

## Coding agents and workflow

- **Workflow:** AI-DLC (AI-Driven Development Life Cycle) **v1.0.1**. Rules are in [`CLAUDE.md`](CLAUDE.md) and [`.aidlc-rule-details/`](.aidlc-rule-details/).
- **Claude Code:** used by Timothy, Carey, Revanth and Erick, and the agent AI-DLC was configured for.
- **GitHub Copilot:** used by Addis for U1 Catalog Data (the code generation plan and the implementation).

---

## 1. Overview

### The problem

Cornell offers thousands of courses each semester. Students who know what job they want ("data scientist at a health company", "UX researcher", "ML engineer") have no tool that connects that goal to specific courses, in the right order:

| Existing tool | Question it answers |
|---|---|
| Class Roster | What is offered this semester? |
| Requirement trackers | What counts toward my major? |
| Course review sites | Is this course good? |
| **Nothing** | **What should I take, and in what order, to be ready for this job?** |

Prerequisites make it harder. They are published as free text, and each department writes them differently, for example *"CS 1110 or CS 1112 and INFO 1300"* (unclear grouping) or *"INFO 2950 or equivalent"* (open-ended). A student who misreads one, or misses a chain such as CS 2110 → CS 3110 → a 4000-level course, can lose a semester. That hurts most for one-year professional master's students.

### Why we used an LLM

The core tasks are language tasks inside a multi-step reasoning loop:

| Task | Why it needs an LLM |
|---|---|
| Career goal → skills | Needs world knowledge about jobs that no Cornell dataset contains |
| Skills → courses | Course descriptions use different words for the same skill ("statistical learning", "predictive modeling") |
| Reading prerequisite text | Inconsistent natural language with edge cases |
| Building and revising a plan | Search, check eligibility, check offerings, search again when blocked, then sequence; plus chat edits such as "I'm abroad in Fall 2027" |

**Where we do not trust the LLM.** Deterministic code handles anything that must be exactly right: prerequisite verdicts, credit totals, ordering, term availability, and course-code validation. Every course the LLM names must come from the catalog; any code not in the loaded catalog is removed before it is shown.

### How the LLM is integrated

```
+---------------------------------------------------------------+
| Web UI: FastAPI + Jinja2 templates + htmx                     |
| Profile | Career & skills | Prerequisite checklist | Plan | Chat |
+-------------------------------+-------------------------------+
                                |
+-------------------------------v-------------------------------+
| U4 Agent and Services: LangGraph + langchain-openai           |
| (OpenAI-compatible client pointed at local Ollama)            |
+------+----------------+------------------+--------------------+
       |                |                  |
+------v------+  +------v--------+  +------v-------------------+
| U1 Catalog  |  | U2 Prereq     |  | U3 Planner               |
| SQLite FTS5 |  | engine        |  | ranker, validator, fixer |
| + Chroma    |  | (deterministic|  | (deterministic)          |
| (fastembed) |  |  evaluator)   |  |                          |
+------+------+  +------+--------+  +--------------------------+
       |                |
+------v----------------v---------------------------------------+
| Committed snapshot: data/snapshot (rosters + prereq rules)    |
+---------------------------------------------------------------+
```

| Step | LLM role | Deterministic safeguard |
|---|---|---|
| Career → skills | Turns a free-text goal into named skills with reasons; asks a follow-up if the goal is vague | Six reviewed careers use team-checked mappings ([`data/reviewed_skills/careers.json`](data/reviewed_skills/careers.json)); the student can edit skills |
| Catalog search | Writes search queries from the skills | Hybrid keyword + embedding search over the snapshot only |
| Prerequisite parsing (offline, optional) | Two independent parses of complex text (`scripts/parse_rules.py --llm`) | Pattern parser for simple text; LLM parses must pass checks or are stored as unverified ("Needs review") |
| Prerequisite verdicts | None | Evaluator returns Met, Not met (with missing courses), or Needs review; original text always shown |
| Semester planning | Picks and places courses | Validator checks order, credits, overlaps, unavailable terms, and offering history; a fixer repairs the rest. No plan is shown unless it passes |
| Explanations | One short paragraph per recommended course | Every course code in the output is checked against the catalog |
| Conversational revision | Handles edits and "why" questions | Changes are re-validated |

Prompts are versioned files in [`src/course_planner/agent/prompts/`](src/course_planner/agent/prompts/). The default model is `qwen3:8b` with `qwen3:4b` as a configured fallback, both run by Ollama on the host.

### Final scope

- **Implemented:** profile intake (including a prerequisite checklist), career-to-skills mapping and side-by-side career comparison, hybrid catalog search, ranked recommendations with explanations and Class Roster links, prerequisite verification, a validated multi-semester plan, chat revision, Markdown export, and an advisory notice on every plan.
- **Data:** 8 subjects (CS, INFO, ORIE, STSCI, MATH, ECE, BTRY, ECON) across 4 terms (FA25, SP26, FA26, SP27): 928 courses and 561 stored prerequisite rules (277 pattern-verified, 284 unverified and shown as "Needs review").
- **Privacy:** runs locally, no login, no name, NetID or email collected; sessions are kept in memory only.
- **Out of scope:** degree audits, enrollment, Cornell SSO, transcript upload, section times, seats, course reviews, saved profiles, AP/transfer credit, hosted deployment.

**Live evaluation** (`qwen3:8b`, 10 profiles, [`evaluation/reports/evaluation-2026-12-17-live.md`](evaluation/reports/evaluation-2026-12-17-live.md)):

| Metric | Result | Target |
|---|---|---|
| Fabricated courses shown | 0 (8 caught by grounding) | 0 |
| Prerequisite verdict agreement (40 cases) | 100% | ≥ 90% |
| Profiles with a plan | 10 of 10 | 10 of 10 |
| Plan validity | 100% | 100% |
| Explanation coverage | 93.7% (metric since revised; live rerun pending) | 100% |
| Median first-plan time | about 151 s | < 90 s |
| Recommendation relevance | Not measured | ≥ 80% |

**Known open items** (from [`build-and-test-summary.md`](aidlc-docs/construction/build-and-test/build-and-test-summary.md)): first-plan time is over target on our laptop; explanation coverage needs a live rerun; relevance review, human keyboard and screen-reader review, and a GitHub Actions run have not been done; the CI dependency audit fails on eight upstream ChromaDB/orjson advisories awaiting a team decision; `demo/record.py` fails `ruff check .`.

### How our team worked together

- We followed AI-DLC: Inception (requirements, user stories, workflow planning, application design, units of work), then Construction (functional design, NFR requirements and design, code generation, build and test). Each stage ended at a gate where the team reviewed and approved the documents.
- Design questions were answered in shared question files, and approvals and decisions are logged in [`aidlc-docs/audit.md`](aidlc-docs/audit.md). Progress is tracked in [`aidlc-docs/aidlc-state.md`](aidlc-docs/aidlc-state.md).
- During Inception each member owned a part: Timothy (repository and AI-DLC setup), Addis (product proposal), Carey (vision and requirements), Revanth (technical environment and application design), Erick (user stories, units of work, evaluation cases).
- During Construction each member owned one unit (see the Team table). Units were built against shared contracts, merged on `main`, then integrated; integration found and fixed real-data bugs that the owners reviewed.
- We worked in one shared GitHub repository and committed to `main`; Dependabot proposes dependency updates.
- Day-to-day coordination happened over iMessage; the team met over Zoom and in person.

---

## 2. How to run the product

### What to install

- **Python 3.12** (CI uses 3.12.12)
- **uv** (CI uses 0.9.21)
- **Ollama**, to run the local LLM
- **Docker Desktop** or Docker Engine with Compose v2, only for the Docker option
- About 5 GB of disk for `qwen3:8b` (about 2.5 GB for `qwen3:4b`)

### LLM setup

```bash
ollama pull qwen3:8b
ollama pull qwen3:4b    # optional fallback
ollama serve            # if Ollama is not already running
```

The app talks to Ollama through its OpenAI-compatible endpoint (`/v1`). No API key is needed for Ollama.

### Settings and keys

```bash
cp .env.example .env
```

`.env` is git-ignored. Never commit a real key. The main settings:

| Setting | Default | Notes |
|---|---|---|
| `LLM_BASE_URL` | `http://host.docker.internal:11434/v1` | Correct for Docker. **Outside Docker, set it to `http://localhost:11434/v1`.** |
| `LLM_MODEL` | `qwen3:8b` | Primary model |
| `LLM_FALLBACK_MODEL` | `qwen3:4b` | Used only when `LLM_USE_FALLBACK=true` |
| `LLM_API_KEY` | empty | Leave empty for Ollama. Set only if you point `LLM_BASE_URL` at another OpenAI-compatible service, e.g. `LLM_API_KEY=your-key-here` |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Downloaded on first index build |
| `CATALOG_SUBJECTS` | `CS,INFO,ORIE,STSCI,MATH,ECE,BTRY,ECON` | Subjects to ingest and index |

See [`.env.example`](.env.example) for the rest (thinking mode, retries, session and concurrency limits, circuit breaker, log level).

### Start the product (local)

```bash
uv sync --frozen --all-groups
uv run python scripts/build_index.py     # once: builds data/index (SQLite + Chroma) from the committed snapshot
uv run uvicorn --factory course_planner.web.main:create_production_app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Startup stops with instructions if `data/index` is missing.

Optional, to refresh the catalog from the Class Roster API before building the index:

```bash
uv run python scripts/ingest_roster.py   # download the roster snapshot
uv run python scripts/parse_rules.py     # parse prerequisite text (add --llm for the LLM parses; slow)
```

To try the UI without an index or a model, set `COURSE_PLANNER_FAKE_SERVICES=1` before starting the server. All responses are then labeled development fixtures, not real plans.

### Start the product (Docker)

Build the index once on the host (above), keep Ollama running on the host, then:

```bash
docker compose up --build
```

The app is published only on http://127.0.0.1:8000 and mounts `data/index` from the host. Stop with Ctrl+C, then `docker compose down`.

### Run the tests

```bash
uv run pytest                     # unit, property-based and integration tests; no model needed
uv run pytest -m llm              # live smoke tests; need Ollama running with the model
```

The same checks CI runs ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

```bash
uv run ruff check .
uv run ruff format --check src/course_planner/web src/course_planner/evaluation tests
uv run mypy src
HYPOTHESIS_PROFILE=ci uv run pytest -m "not llm" --cov=course_planner --cov-report=term --cov-fail-under=70
```

CI also requires 90% coverage for the catalog, prerequisite and planner packages, and runs `pip-audit` on the locked dependencies.

### Run the evaluation

```bash
uv run python scripts/run_evaluation.py          # fixture and prerequisite-case report
uv run python scripts/run_evaluation.py --live   # runs the 10 profiles on the model (minutes per profile)
```

Reports are written to [`evaluation/reports/`](evaluation/reports/).

---

## 3. Repository structure

```
.
├── src/course_planner/     # application code
│   ├── catalog/            # U1: roster client, snapshot, index, hybrid search, grounding
│   ├── prereq/             # U2: rule parser, evaluator, checklist, chains
│   ├── planner/            # U3: ranker, validator, fixer, editor
│   ├── agent/              # U4: LLM gateway, LangGraph agent, services, prompts
│   ├── web/                # U5: FastAPI app, routes, templates
│   ├── evaluation/         # U5: evaluation runner and reports
│   └── resilience/         # retry, circuit breaker, cache, limits
├── scripts/                # ingest, parse rules, build index, evaluation
├── data/                   # committed snapshot and reviewed career skills (data/index is built locally)
├── evaluation/             # profiles, labeled prerequisite cases, reports
├── tests/                  # unit, property-based (Hypothesis) and integration tests
├── demo/                   # demo recording script
├── docs/                   # vision and technical environment
├── aidlc-docs/             # AI-DLC documents, state and audit log
├── .aidlc-rule-details/    # AI-DLC v1.0.1 rules
├── Dockerfile, docker-compose.yml
└── pyproject.toml, uv.lock
```

## 4. Key documents

| Document | Contents |
|---|---|
| [`docs/vision.md`](docs/vision.md) | Problem, users, vision, MVP scope, risks |
| [`docs/technical-environment.md`](docs/technical-environment.md) | Tech stack, models, security and testing standards |
| [`aidlc-docs/inception/requirements/requirements.md`](aidlc-docs/inception/requirements/requirements.md) | Functional and non-functional requirements |
| [`aidlc-docs/inception/user-stories/stories.md`](aidlc-docs/inception/user-stories/stories.md) | User stories with acceptance criteria |
| [`aidlc-docs/inception/application-design/unit-of-work.md`](aidlc-docs/inception/application-design/unit-of-work.md) | Units of work, owners, dependencies |
| [`aidlc-docs/construction/build-and-test/build-and-test-summary.md`](aidlc-docs/construction/build-and-test/build-and-test-summary.md) | Test results, live evaluation, open deviations |
| [`aidlc-docs/aidlc-state.md`](aidlc-docs/aidlc-state.md) | Current AI-DLC stage |
| [`aidlc-docs/audit.md`](aidlc-docs/audit.md) | Decision and approval log |
