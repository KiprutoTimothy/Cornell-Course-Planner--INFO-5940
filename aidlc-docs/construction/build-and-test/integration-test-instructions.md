# Integration Test Instructions

## Current automated integration coverage

The integration tests use FastAPI's in-process test client and injected fake services. They verify web routes, session/security behavior, accessibility structure, streamed export, and evaluation reporting without requiring Ollama.

```bash
uv run pytest tests/integration -q
```

The full CI-profile run included these tests and passed. This is not evidence that real U4 services or either real MVP journey works.

## Real-service integration: blocked

U4's implementations are not present in this checkout. After U4 provides the services defined in [services.md](../../inception/application-design/services.md):

1. Wire real providers without changing the existing route/view-model contracts.
2. Verify startup checks and shallow/deep health against the actual catalog, index, embedding model, and LLM runtime.
3. Run profile, career, checklist, plan, conflict resolution, chat revision, and export journeys against real services.
4. Run both MVP journeys from [vision.md](../../../docs/vision.md), checking that no fabricated course reaches a response and that invalid plans are not returned.
5. Record the observed results and failures; do not substitute fake-service output for real outcomes.
6. Run `uv run python scripts/run_evaluation.py` only after it is wired to execute real U4/U1/U2/U3 evaluation. The current command validates and counts the 10 profiles and 40 reviewed prerequisite cases but leaves all five outcome metrics unmeasured.

Manual browser, laptop, screen-reader, and container restart checks are not part of the current in-process suite. See [performance-test-instructions.md](./performance-test-instructions.md) and [security-test-instructions.md](./security-test-instructions.md) for other outstanding checks.
