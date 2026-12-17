# Integration Test Instructions

## Current automated integration coverage

Most integration tests use FastAPI's in-process test client and injected fake services. They verify web routes, session/security behavior, accessibility structure, streamed export, and evaluation reporting without requiring Ollama.

```bash
uv run pytest tests/integration -q
```

`tests/integration/test_real_services.py` runs the web app on the real U1 to U4 services: the index is built from the fixture snapshot, and only the chat model (scripted) and the embedder (fixed vectors) are fakes. It covers profile, courses, constraints, career goal, plan, chat, export, checklist, deep health, a model outage, and the production factory.

`tests/integration/test_resiliency_drills.py` runs drills DR-1 to DR-4, DR-7 and DR-8 on the real services with a scripted model.

## Real-service integration with a live model

The web layer is wired to U4 (`web/real_services.py`, `web/composition.py`, `web/main.py`; plan: `aidlc-docs/construction/plans/u4-u5-integration-plan.md`). Status with the real roster index and a live model, as of 2026-12-17:

1. (Done) Wire real providers without changing the existing route/view-model contracts.
2. (Done) Startup checks and shallow/deep health against the real catalog, index, embedding model and LLM runtime: DR-5 and DR-6 in [build-and-test-summary.md](./build-and-test-summary.md).
3. (Done) Run the 10 evaluation profiles end to end on real services and record the outcome metrics:

   ```bash
   LLM_BASE_URL=http://localhost:11434/v1 uv run python scripts/run_evaluation.py --live
   ```

   Report: `evaluation/reports/evaluation-2026-12-17-live.md`. Outside Docker, `LLM_BASE_URL` must point at `localhost`; the `.env` default works only inside the container. Without `--live`, the command only validates and counts the fixtures.
4. (Open) Run both MVP journeys from [vision.md](../../../docs/vision.md) in the browser and record the result.
5. Record observed results and failures; do not substitute fake-service output for real outcomes.

Live smoke tests: `uv run pytest -m llm` (needs Ollama with the configured model). Manual browser and screen-reader checks are not part of the in-process suite. See [performance-test-instructions.md](./performance-test-instructions.md) and [security-test-instructions.md](./security-test-instructions.md) for other outstanding checks.
