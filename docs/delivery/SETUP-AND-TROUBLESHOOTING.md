# AlphaLens setup and troubleshooting

## Supported local environment

- Windows 11 or a comparable Docker-capable development host;
- Node.js 24 or newer;
- pnpm 11;
- Python 3.13;
- uv;
- Docker Desktop with Docker Compose v2;
- enough local disk for immutable source, viewer, vector, index, and database
  artifacts;
- AVX2-capable CPU for the accepted Qwen ONNX profile.

The accepted deployment is a local single-node Docker Compose environment. It
is not a cloud production topology.

## Install workspace dependencies

From the repository root:

```powershell
pnpm install --frozen-lockfile
uv sync --frozen --all-packages
```

Copy local configuration without committing it:

```powershell
Copy-Item .env.example .env
```

At minimum, replace the local Admin password and session signing key. Do not
commit `.env`, source-provider credentials, private documents, or model tokens.

## Start the accepted stack

```powershell
docker compose up -d --build migrate api worker web
docker compose ps
```

Default local endpoints:

| Surface | Address |
|---|---|
| Web | `http://127.0.0.1:4173` |
| API readiness | `http://127.0.0.1:8000/api/v1/health/ready` |
| API docs | `http://127.0.0.1:8000/api/v1/docs` |
| Elasticsearch | `http://127.0.0.1:9200` |
| MinIO API | `http://127.0.0.1:9000` |
| MinIO console | `http://127.0.0.1:9001` |
| PostgreSQL | `127.0.0.1:5432` |

For frontend development with hot reload:

```powershell
pnpm --filter @alphalens/web dev
```

The development Web is normally available at `http://127.0.0.1:5173` and uses
the local API.

## Build the final public-data foundation

Source acquisition is an explicit networked build step. Runtime Agent tasks do
not reacquire documents or access unrestricted networks.

```powershell
uv run python scripts/build_m21_final_corpus.py --write
uv run python scripts/build_m21_final_market.py --write
uv run python scripts/build_m21_final_dataset.py --write
uv run python scripts/build_m21_final_index.py --write
```

The selected-Qwen final index is intentionally CPU-expensive. It is resumable:
verified per-document caches are reused, and the script refuses identity drift.
Do not run two writers against the same vector-cache root.

These write commands are for reconstructing a missing development foundation or
a new versioned experiment. They are not required for read-only validation of
the accepted release.

After publication:

```powershell
docker compose up -d --build migrate api worker web
uv run python scripts/validate_m21_final_foundation.py
```

## Verify the accepted final evidence

The sealed Final Holdback already executed exactly once on 2026-08-08. Its
accepted report must not be regenerated. Run the read-only chain instead:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_final_retrieval.py
uv run python scripts/build_m22_unified_eval.py
uv run python scripts/run_m22_performance_acceptance.py
uv run python scripts/run_m22_security_acceptance.py
uv run python scripts/validate_m22_unified_acceptance.py
uv run python scripts/write_m23_browser_acceptance.py
uv run python scripts/validate_m23_final_delivery.py
```

Without `--write`, the M22 builders/runners and M23 browser writer verify the
committed canonical reports. A future corpus, model, retrieval policy, or prompt
experiment must use new versioned identities and a new holdback protocol; it
must not overwrite or relabel the accepted evidence.

## Execute a queued document operation

The Web/API records typed operations; it does not run arbitrary commands. For
a queued reparse, rechunk, re-embed, or reindex operation:

```powershell
uv run python scripts/run_m23_document_operation.py `
  --operation-id op_0123456789abcdef0123456789abcdef
```

The operation ID must already exist in PostgreSQL. `DELETE` and
`VERIFY_PIPELINE` are not executable through this CLI. Final-corpus source
deletion is intentionally blocked.

## Regenerate the API contract

```powershell
uv run python scripts/export_openapi.py
pnpm generate:api-client
```

Run the two commands twice before final delivery. Both
`packages/typescript/api-client/openapi.json` and
`packages/typescript/api-client/src/schema.d.ts` must remain byte-identical.

## Required repository verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
```

## Troubleshooting

### API reports `FOUNDATION_UNAVAILABLE`

Check these in order:

1. final corpus, market, Dataset, embedding Manifest, and index Report exist;
2. Elasticsearch is healthy;
3. the physical index and `alphalens_final_corpus_current` Alias exist;
4. indexed Child count is 58,269;
5. API was restarted after final artifacts were published.

Run:

```powershell
uv run python scripts/build_m21_final_index.py
uv run python scripts/validate_m21_final_foundation.py
```

The non-writing build verifies existing identities and reports the first
missing or conflicting layer.

### Final embedding appears stalled

The ONNX CPU process can spend a long time on a large filing with no terminal
output. Check CPU time and recent cache manifests before stopping it:

```powershell
Get-Process python | Select-Object Id,CPU,WorkingSet,StartTime
Get-ChildItem data/raw/model-vectors/final-corpus-v1 `
  -Recurse -Filter cache-manifest.json |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 5 FullName,LastWriteTime
```

If CPU time and cache timestamps are advancing, the build is healthy. Restart
only after confirming the process has exited or made no progress; the next run
will verify and reuse completed caches.

### Vitest workers fail to start during embedding

The Qwen process can temporarily exhaust CPU or memory. Run the affected test
with one thread, or wait for the embedding build:

```powershell
pnpm --filter @alphalens/web exec vitest run path/to/test.tsx `
  --pool=threads --maxWorkers=1 --no-file-parallelism
```

Do not treat worker-start timeout as a test assertion failure.

### Admin login works but mutation returns 403

- verify the browser accepted the signed session cookie;
- read the CSRF token returned by the Admin-session endpoint;
- send the matching `X-CSRF-Token` header;
- ensure cookie path and API path both use `/api/v1`;
- do not reuse an expired session.

### Operation returns 422

Operations accept exactly one request field, `action`. Extra `command`, `path`,
`sql`, `python`, `url`, provider, or model fields are intentionally rejected.

### Worker task remains queued

```powershell
docker compose ps
docker compose logs --tail 200 worker
docker compose logs --tail 200 api
```

Confirm migrations are at head and the Worker can reach PostgreSQL. Do not run
the API as a substitute Worker; background execution belongs to the independent
Worker process.

### Elasticsearch index or Alias conflicts

Do not mutate an accepted physical index. Verify the report, create the
deterministic immutable index if absent, then atomically switch the Alias. If an
existing index has different `_meta`, count, or Child IDs, stop and diagnose the
identity conflict.

### PDF Citation opens the wrong region

Verify document ID, viewer PDF hash, one-based page number, and normalized BBox.
The browser converts normalized server coordinates to the current PDF.js
viewport; it must not infer page or coordinates from answer text.

### Clean-volume acceptance without deleting development data

Use a distinct Compose project name and distinct host ports. This creates
separate named volumes. Resolve and inspect the project name before using
`docker compose down -v`; never target the active development project by
accident.
