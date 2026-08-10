# M25 Security and Quality Hardening

- Status: `M25_SECURITY_QUALITY_ACCEPTED`
- Executed on: 2026-08-10
- Scope: local public-data prototype; no production approval or SLA
- Related plan: `docs/plans/M25-security-quality-hardening.md`
- Architecture decision: ADR-0030

## Accepted outcome

M25 hardens the completed AlphaLens prototype without adding a RAG capability,
changing frozen evaluation labels, or enabling a real Answer LLM/VLM. The
accepted change covers dependency security, browser delivery, local runtime
exposure, readiness behavior, request-guard memory bounds, CI maintenance, and
public repository governance.

## Dependency and browser security

- `pdfjs-dist` is resolved once at version `6.2.108`.
- The PDF.js API and ES-module Worker are emitted from the same package.
- PDF.js v6 no longer exposes the legacy `isEvalSupported` document-load
  option used by older releases, so the adapter does not pass an unsupported
  property.
- Nginx serves `.mjs` as JavaScript and sends a CSP that permits the required
  same-origin/module-worker path while denying objects, framing, camera,
  microphone, and geolocation.
- `pnpm audit --prod --audit-level moderate` reported no known vulnerabilities.

One browser check initially exposed a `5.7.284` API / `6.2.108` Worker mismatch
from a Vite process that had remained alive across the dependency upgrade.
Restarting the development process rebuilt Vite's optimized dependency cache;
the repository itself contained only `6.2.108`. The repeated live check then
loaded both documents successfully and produced:

| PDF browser signal | Result |
|---|---:|
| Canvas elements | 2 |
| Ready PDF pages | 2 |
| Server-owned normalized BBox highlights | 2 |
| Console errors/warnings | 0 |

The rendered comparison used the real public TransUnion original and amendment
snapshots. Rendering remained CPU/document dependent and is not a latency or
production-SLA claim.

## Frontend delivery

Six workspaces now load as route chunks. The accepted production build emitted:

| Chunk | Minified | Gzip |
|---|---:|---:|
| Entry | 336.69 kB | 106.60 kB |
| Research | 222.99 kB | 63.47 kB |
| Unified Eval | 48.60 kB | 16.63 kB |
| Corrections | 23.75 kB | 7.73 kB |
| Multimodal | 20.44 kB | 6.92 kB |
| Operations | 18.16 kB | 6.08 kB |
| Final Foundation | 10.67 kB | 3.79 kB |

The earlier monolithic entry observation was approximately `1,188 kB`.
ECharts remains an asynchronous `511.07 kB` chunk and PDF.js emits a separate
`1,312.45 kB` module Worker asset. These are disclosed build advisories, not
failed gates.

Browser checks covered `/research`, `/corrections`, `/multimodal`,
`/foundation`, `/eval`, and `/operations` at the default desktop viewport and a
`390 × 844` mobile override:

- no document-level horizontal overflow;
- no console error or warning;
- the English default route shell contained no Han text except the intentional
  `中文` locale control;
- localized correction examples retained manually authored text while using
  the selected language for new example choices;
- mobile API health displays the actionable state without truncating the
  environment suffix.

No Playwright dependency was added. The deterministic in-app browser smoke was
used instead, preserving the approved dependency boundary.

Frozen domain payloads and source-document text retain their recorded language;
the M25 audit covers the product shell and default route presentation rather
than rewriting immutable API evidence.

## Runtime hardening

`/api/v1/health/live` remains process-only. `/api/v1/health/ready` checks the
dependencies required by the local API:

1. PostgreSQL `SELECT 1`;
2. Elasticsearch ping with a one-second timeout and no retry;
3. MinIO bucket existence or the configured local object-store directory.

Failure returns HTTP `503` with `status=not_ready` and does not disclose
connection details. The readiness probe is injectable for deterministic tests.

The single-process request guard now reclaims inactive client buckets when its
bounded map reaches the threshold. This prevents unbounded stale-key growth
without changing active rate limits. It remains a local in-memory control, not
a distributed rate limiter.

Compose publishes Web, API, PostgreSQL, Elasticsearch, MinIO API, and MinIO
Console ports on `127.0.0.1` by default.

## Repository governance

- GitHub Actions use current official major versions with concurrency and job
  timeouts.
- Dependabot covers GitHub Actions and pnpm dependencies.
- `SECURITY.md`, `CONTRIBUTING.md`, and issue templates are present.
- unused screenshots and presentation-oriented delivery wording were removed.
- generated OpenAPI/TypeScript contracts and immutable Eval artifacts receive
  appropriate GitHub diff treatment.
- no software license was selected without an explicit user decision.
- no credentials, `.env`, private PDF, or ignored raw-data path is tracked.

## Verification

| Gate | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| `pnpm test` | 23 files / 82 tests PASS |
| `pnpm build` | PASS; 709 modules transformed |
| `uv run ruff check .` | PASS |
| `uv run pyright` | 0 errors / 0 warnings |
| `uv run pytest` | 409 tests PASS |
| `docker compose config --quiet` | PASS |
| `pnpm audit --prod --audit-level moderate --registry=https://registry.npmjs.org/` | PASS |
| `git diff --check` | PASS |

Pytest retains one third-party Starlette `TestClient` deprecation warning; no
project lint, type, or test failure remains.

## Retained boundaries

```text
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

M25 did not rerun the sealed M22 Final Holdback and did not mutate accepted
M22/M23 evaluation reports.
