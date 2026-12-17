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

### Re-check and proposed disposition (2026-12-17, needs team approval)

Re-run on 2026-12-17: the same eight findings, none with a fix version. `chromadb` 1.5.9 and `orjson` 3.13.0 are the latest releases on PyPI, and `orjson` is only a dependency of `chromadb` (`uv tree --invert --package orjson`). Upgrading is not possible today.

| Finding | What it affects | Exposure in this app |
|---|---|---|
| PYSEC-2026-311, -3814 (code injection) | The Chroma **server** API | None: the app uses the embedded `chromadb.PersistentClient` in-process; no Chroma server runs and no Chroma port is opened |
| PYSEC-2026-3815, -3813 (authorization) | Chroma server auth providers and RBAC | None: no Chroma auth or multi-user server is used |
| PYSEC-2026-4403 to -4406 (memory safety) | `orjson.dumps`/`loads` on crafted input | Low: Chroma serializes the team's own catalog data and numeric filters; student text reaches Chroma only as an embedding vector, never as JSON for orjson to parse |

**Proposed disposition** (not applied): accept the eight findings until 2027-01-31 or until a fix version appears, whichever is first, by adding `--ignore-vuln <id>` for each ID to the CI audit step with a comment that links this section. Keep the app's Chroma use embedded and never expose Chroma over the network. Re-run the audit weekly. The team decides; CI is unchanged until then.

## Manual review still needed

- Review keyboard navigation and perform a human screen-reader pass.
- DR-1 to DR-4, DR-7 and DR-8 run automatically in `tests/integration/test_resiliency_drills.py` (real services, scripted model). DR-5 (index rebuild, timed) and DR-6 (container restart) are manual; both passed on 2026-12-17 (see build-and-test-summary.md). Repeat them after a change to the index build or the container setup.
- Re-run this audit after any dependency change.
