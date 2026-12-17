# Integration Test Instructions

## Current automated integration coverage

The integration tests use FastAPI's in-process test client and injected fake services. They verify web routes, session/security behavior, accessibility structure, streamed export, and evaluation reporting without requiring Ollama.

```bash
uv run pytest tests/integration -q
```

`tests/integration/test_real_services.py` runs the web app on the real U1 to U4 services: the index is built from the fixture snapshot, and only the chat model (scripted) and the embedder (fixed vectors) are fakes. It covers profile, courses, constraints, career goal, plan, chat, export, checklist, deep health, a model outage, and the production factory.

## Real-service integration: wired, live checks outstanding

The web layer is wired to U4 (`web/real_services.py`, `web/composition.py`, `web/main.py`; plan: `aidlc-docs/construction/plans/u4-u5-integration-plan.md`). Still to do with the real roster index and a live model:

1. (Done) Wire real providers without changing the existing route/view-model contracts.
2. Verify startup checks and shallow/deep health against the actual catalog, index, embedding model, and LLM runtime.
3. Run profile, career, checklist, plan, conflict resolution, chat revision, and export journeys against real services.
4. Run both MVP journeys from [vision.md](../../../docs/vision.md), checking that no fabricated course reaches a response and that invalid plans are not returned.
5. Record the observed results and failures; do not substitute fake-service output for real outcomes.
6. Run `uv run python scripts/run_evaluation.py` only after it is wired to execute real U4/U1/U2/U3 evaluation. The current command validates and counts the 10 profiles and 40 reviewed prerequisite cases but leaves all five outcome metrics unmeasured.

Manual browser, laptop, screen-reader, and container restart checks are not part of the current in-process suite. See [performance-test-instructions.md](./performance-test-instructions.md) and [security-test-instructions.md](./security-test-instructions.md) for other outstanding checks.
