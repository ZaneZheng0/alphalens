# AlphaLens Implementation Status

> Last updated: 2026-07-31
> Current milestone: M1 Deterministic Fixture Vertical Slice — complete
> Product source of truth: `AlphaLens_PRD_v2.0.md`

## Status legend

- ✅ Completed and verified
- 🚧 In progress
- ⬜ Not started
- 🧪 Scaffolded but not a completed product capability

## M0 Bootstrap

| Capability | Status | Evidence |
|---|---|---|
| Git repository | ✅ | Local `main` tracking private `origin/main` |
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
| GitHub Actions | ✅ | Run `30607159790` passed Frontend, Python, Contract drift, and Docker Compose jobs |
| ADR process | ✅ | Template and ADR-0001 |

## M1 Deterministic Fixture Vertical Slice

| Capability | Status | Evidence |
|---|---|---|
| Public filing fixture | ✅ | Apple Inc. 2024 Form 10-K provenance manifest |
| Research Task API | ✅ | Create task and fetch completed snapshot |
| Structured ResearchAnswer | 🧪 | Deterministic server-owned summary and Claim |
| Claim-Level Citation metadata | 🧪 | Server-owned evidence, document, page, and quote mapping |
| Generated frontend contract | ✅ | Pydantic → OpenAPI → TypeScript |
| Research Workbench | 🧪 | Query, Trace, Answer, Claim, and Evidence panels |
| Citation interaction | 🧪 | Zustand selection plus Citation detail request |
| Capability disclosure | ✅ | Response states no retrieval and no model call |
| Failure paths | ✅ | Unsupported query/filter and unknown identifier handling |
| GitHub Actions | ✅ | Pull Request run `30617665673` passed all four jobs |

## Product capabilities

The following PRD capabilities are intentionally not implemented after M1:

| Capability | Status |
|---|---|
| Public-data ingestion | ⬜ |
| DocumentIR and PDF parsing | ⬜ |
| Chunking and embedding | ⬜ |
| Elasticsearch retrieval | ⬜ |
| Temporal/version RAG | ⬜ |
| Agent state machine and tools | ⬜ |
| Context Compiler | ⬜ |
| ResearchAnswer production generation and validation | ⬜ |
| PDF.js page navigation and Bounding Box highlighting | ⬜ |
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
| GitHub Actions run `30607159790` | Passed (4 jobs) |

Known non-blocking toolchain observations:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx` compatibility path.
- `pnpm peers check` reports an optional Vite/Rolldown WASM peer-version warning; normal install, lint, typecheck, test, and build pass.
- The successful GitHub Actions run emitted Node.js 20 deprecation notices for third-party actions and a non-fatal duplicate `setup-uv` cache reservation notice.
- A full `docker compose up -d --wait --wait-timeout 360` smoke run was attempted, but an external registry download ended with `EOF`. Compose validation and the Web/API/Worker image builds passed; full infrastructure startup smoke remains pending.

## M1 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 10 tests passed |
| Fixture manifest parse | Passed |
| OpenAPI and TypeScript regeneration stability | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| Desktop browser interaction | Passed |
| 390px responsive overflow check | Passed |
| Browser console errors | None |
| GitHub Actions run `30617665673` | Passed (4 jobs) |

Known M1 boundaries:

- The research service is synchronous, immutable, and supports one documented query.
- The official filing opens externally; AlphaLens does not yet download or render it.
- The returned answer is deterministic fixture data, not retrieval or model output.

## Next milestone

M2 should create a reproducible document foundation behind the frozen M1 contract:

```text
Versioned manifest
→ controlled source acquisition
→ SHA-256 and immutable snapshot
→ document metadata
→ object storage adapter
→ existing ResearchAnswer/Citation contract
```

M2 should not add embeddings or retrieval until document identity, provenance, and
content access are deterministic.
