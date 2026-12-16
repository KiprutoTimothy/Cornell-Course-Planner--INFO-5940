# Security Test Instructions

## Automated web security checks

Run the integration tests, lint, and type checks:

```bash
uv run pytest tests/integration/test_web_shell.py tests/integration/test_export_shell.py -q
uv run ruff check .
uv run mypy src
```

The verified suite covers security headers, CSRF rejection, bounded request bodies, chat rate limits, session isolation/limits, generic errors, safe roster links, and request-log privacy. It is not a penetration test or human security review.

## Locked dependency audit

CI exports the locked dependencies and runs `pip-audit==2.9.0`:

```bash
uv export --frozen --all-groups --no-emit-project --no-hashes --no-annotate \
  --output-file /tmp/course-planner-requirements.txt
uv tool run --from pip-audit==2.9.0 pip-audit \
  -r /tmp/course-planner-requirements.txt
```

The audit run on 2026-12-16 found eight unresolved findings and no fix versions in its output:

- `chromadb==1.5.9`: `PYSEC-2026-311`, `PYSEC-2026-3814`, `PYSEC-2026-3815`, `PYSEC-2026-3813`
- `orjson==3.13.0`: `PYSEC-2026-4404`, `PYSEC-2026-4405`, `PYSEC-2026-4403`, `PYSEC-2026-4406`

As configured, the CI audit job will fail until the team upgrades to safe versions or records an approved, time-bounded disposition and updates the audit policy accordingly. Do not suppress findings without team approval.

## Manual review still needed

- Review keyboard navigation and perform a human screen-reader pass.
- Run the applicable DR-1 through DR-8 resiliency drills in [nfr-design-patterns.md](../shared/nfr-design/nfr-design-patterns.md). Real model-runtime drills require U4; index-loss and container-restart drills require the supported laptop setup.
- Re-run this audit after any dependency change.
