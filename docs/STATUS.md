# AlphaLens Implementation Status

> Last updated: 2026-07-31
> Current milestone: M0 Bootstrap
> Product source of truth: `AlphaLens_PRD_v2.0.md`

## Status legend

- ✅ Completed and verified
- 🚧 In progress
- ⬜ Not started
- 🧪 Scaffolded but not a completed product capability

## M0 Bootstrap

| Capability | Status | Evidence |
|---|---|---|
| Git repository | ✅ | Local repository on `main` |
| Development guidance | ✅ | Root `AGENTS.md` |
| pnpm workspace | ✅ | `pnpm-workspace.yaml` |
| uv workspace | ✅ | Root and member `pyproject.toml` files |
| React/Vite web | 🧪 | Bootstrap page and health-query test |
| FastAPI API | 🧪 | Liveness/readiness endpoints |
| Python worker | 🧪 | Idle heartbeat process |
| TypeScript API client | 🧪 | OpenAPI generation pipeline |
| Docker Compose | 🧪 | Web/API/Worker/PostgreSQL/Elasticsearch/MinIO |
| Frontend quality gates | ✅ | ESLint, TypeScript, Vitest, Vite build |
| Python quality gates | ✅ | Ruff, Pyright, Pytest |
| GitHub Actions | 🧪 | Workflow created; remote run requires first push |
| ADR process | ✅ | Template and ADR-0001 |

## Product capabilities

The following PRD capabilities are intentionally not implemented in M0:

| Capability | Status |
|---|---|
| Public-data ingestion | ⬜ |
| DocumentIR and PDF parsing | ⬜ |
| Chunking and embedding | ⬜ |
| Elasticsearch retrieval | ⬜ |
| Temporal/version RAG | ⬜ |
| Agent state machine and tools | ⬜ |
| Context Compiler | ⬜ |
| ResearchAnswer validation | ⬜ |
| Selective multimodal analysis | ⬜ |
| Gold Dataset and RAG Eval | ⬜ |

## M0 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 1 test passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 5 tests passed |
| OpenAPI export and TypeScript generation | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |

Known non-blocking toolchain observations:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx` compatibility path.
- `pnpm peers check` reports an optional Vite/Rolldown WASM peer-version warning; normal install, lint, typecheck, test, and build pass.

## Next milestone

M1 should create a minimal vertical slice with a very small public-document fixture:

```text
Web
→ FastAPI
→ deterministic fixture lookup
→ structured answer placeholder
→ citation metadata
```

M1 must not optimize retrieval before the end-to-end contract is proven.
