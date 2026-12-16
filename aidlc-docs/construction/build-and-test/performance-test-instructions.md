# Performance Test Instructions

## Scope and status

The requirements define a 90-second target for first-plan generation, but the real U4 planning path is not available. No end-to-end load test or first-plan timing was run, so there is no measured response-time, throughput, or concurrency result to report.

The existing planner and prerequisite micro-performance tests can be run with:

```bash
uv run pytest \
  tests/unit/planner/test_performance.py \
  tests/unit/prereq/test_performance.py -q
```

These are component-level checks; they do not demonstrate the end-to-end first-plan target.

## Required follow-up

After real U4 integration:

1. Run the first-plan journey with the supported local model and representative catalog/index data.
2. Record model, machine, cold/warm state, run count, and first-plan duration.
3. Compare the measured duration with the 90-second target and report failures without substituting fake-service timings.
4. Select and document a representative concurrency/load profile before claiming throughput or capacity results; no numeric throughput target is currently recorded in these U5 artifacts.
