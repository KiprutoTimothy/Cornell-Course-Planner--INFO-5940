# Performance Test Instructions

## Scope and status

The requirements define a 90-second target for first-plan generation (NFR-1.1). The live evaluation on 2026-12-17 measured it end to end on the real services with `qwen3:8b`: the median first-plan time was about 151 s over 10 profiles, so the target **fails** on this laptop (known deviation D-1 in [build-and-test-summary.md](./build-and-test-summary.md)). No load or concurrency test was run, so there is no throughput or capacity result.

To measure first-plan time again:

```bash
LLM_BASE_URL=http://localhost:11434/v1 uv run python scripts/run_evaluation.py --live
```

Outside Docker, `LLM_BASE_URL` must point at `localhost`; the `.env` default (`host.docker.internal`) works only inside the container.

The existing planner and prerequisite micro-performance tests can be run with:

```bash
uv run pytest \
  tests/unit/planner/test_performance.py \
  tests/unit/prereq/test_performance.py -q
```

These are component-level checks; they do not demonstrate the end-to-end first-plan target.

## Required follow-up

1. (Done 2026-12-17) Run the first-plan journey with the supported local model and the real catalog index.
2. Record machine and cold/warm state next to each timing; the 2026-12-17 report records the model and per-profile times only.
3. (Done) Compare the measured duration with the 90-second target: fail, recorded as D-1.
4. Select and document a representative concurrency/load profile before claiming throughput or capacity results; no numeric throughput target is currently recorded in these U5 artifacts.
