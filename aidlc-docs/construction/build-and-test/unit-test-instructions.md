# Unit and Property Test Instructions

## Run unit tests

```bash
uv run pytest tests/unit -q
```

## Run property-based tests

```bash
HYPOTHESIS_PROFILE=ci uv run pytest tests/property -q
```

The CI profile makes property runs deterministic and Hypothesis reports reproduction information for failures. Property tests cover course normalization, skill-list round trips, planner/prerequisite properties, and stateful session-store invariants. Example-based tests remain in place for concrete route, security, and business behavior.

## Run the full CI test selection

```bash
HYPOTHESIS_PROFILE=ci uv run pytest -m "not llm" \
  --cov=course_planner --cov-report=term --cov-fail-under=70 -q
```

The verified result on 2026-12-17 was 573 passed, 0 failed, 3 deselected, with 94.4% total coverage. The 3 deselected tests carry the `llm` marker: they need a running local model (`uv run pytest -m llm`).

## Coverage floors

After the full test run, CI checks the core subsystems separately:

```bash
uv run coverage report --fail-under=90 --include='src/course_planner/catalog/*'
uv run coverage report --fail-under=90 --include='src/course_planner/prereq/*'
uv run coverage report --fail-under=90 --include='src/course_planner/planner/*'
```

The verified coverage (2026-12-17) was 92% for catalog, 99% for prerequisites, and 98% for planner.
