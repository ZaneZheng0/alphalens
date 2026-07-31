# AlphaLens Implementation Status

> Last updated: 2026-07-31
> Current milestone: M3 Deterministic PDF Preflight and DocumentIR — complete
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

## M2 Reproducible Document Foundation

| Capability | Status | Evidence |
|---|---|---|
| Versioned document identity | ✅ | Strict Manifest includes source URL, host, byte size, SHA-256, MIME, and filename |
| Controlled public-source acquisition | 🧪 | Worker CLI accepts a safe Manifest filename and one allowlisted Apple filing |
| Source security boundary | ✅ | HTTPS, exact host, public IP, no redirects, timeout, size, MIME, PDF magic, and Hash checks |
| Idempotent immutable snapshot | ✅ | First local/MinIO run `STORED`; repeat run `ALREADY_PRESENT` without another download |
| Object-store abstraction | ✅ | Local filesystem and MinIO adapters behind `DocumentObjectStore` |
| Document metadata API | ✅ | `GET /api/v1/documents/{document_id}` |
| Document content API | ✅ | Full PDF and one RFC-style byte range with immutable headers |
| Explicit content failure state | ✅ | Known metadata without an object returns `document_content_unavailable` |
| Manifest-backed Citation projection | ✅ | M1 document metadata, page locator, Hash, and content URL come from the catalog |
| Evidence Folio provenance UI | 🧪 | Snapshot status, compact SHA-256, local snapshot, and official-source actions |
| MinIO integration | ✅ | Real source stored, inspected, and range-streamed through MinIO |
| Full Compose startup | ✅ | Web, API, Worker, PostgreSQL, Elasticsearch, and MinIO reached healthy/running state |
| GitHub Actions | ✅ | Draft PR run `30622799251` passed all four jobs |

## M3 Deterministic PDF Preflight and DocumentIR

| Capability | Status | Evidence |
|---|---|---|
| Exact parser identity | ✅ | PyMuPDF `1.28.0`, committed `pymupdf-v1`, runtime mismatch fails closed |
| Parser-independent DocumentIR | ✅ | Frozen Document/Page/Block/Artifact contracts in `alphalens-core` |
| Deterministic coordinates | ✅ | Rendered-orientation normalized top-left BBox with committed 6-decimal precision |
| Canonical derived artifact | ✅ | Stable UTF-8 JSON, sorted keys, no wall-clock timestamp, byte-level SHA-256 |
| Derived cache identity | ✅ | Source SHA-256 + parser fingerprint object key |
| Idempotent derived storage | ✅ | Local and MinIO `STORED`, then `ALREADY_PRESENT` with identical IR Hash |
| Structural quality state | ✅ | `PARSED` / `PARTIALLY_PARSED`; explicit `FAILED` / `QUARANTINED` CLI failures |
| Parse metadata API | ✅ | `GET /api/v1/documents/{document_id}/parse` |
| Citation locator correction | ✅ | Real PDF verifies page 22, pageIndex 21, printed page 19, Block 27, and two quote Rects |
| Evidence Folio parse UI | 🧪 | Parser/config, page/Block counts, quality disclosure, and coordinate contract |
| Parser failure persistence | ⬜ | PostgreSQL job/failure history remains a later milestone |
| GitHub Actions | ✅ | Draft PR run `30628816733` passed all four jobs |

## Product capabilities

The following PRD capabilities are intentionally not completed after M3:

| Capability | Status |
|---|---|
| Public-data ingestion | 🧪 Single allowlisted document and explicit CLI only |
| DocumentIR and PDF parsing | ✅ Deterministic PyMuPDF fast path only; no OCR/parser router |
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

- At the M1 commit, the research service was synchronous, immutable, and supported one
  documented query.
- At the M1 commit, the official filing opened externally and AlphaLens did not retain
  its bytes.
- The answer remains deterministic fixture data, not retrieval or model output.

## M2 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 26 tests passed |
| OpenAPI and TypeScript regeneration stability | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 360` | Passed; all six services healthy/running |
| Real Apple source verification | 963,934 bytes; SHA-256 `319e…a0d4` |
| Local ingestion | `STORED`, then `ALREADY_PRESENT` |
| MinIO ingestion | `STORED`, then `ALREADY_PRESENT` |
| Container Worker ingestion | `ALREADY_PRESENT` |
| Local and MinIO Range API | `206`, correct `Content-Range`, `%PDF-` prefix |
| Desktop browser interaction | Passed |
| 390px responsive overflow check | Passed; no horizontal overflow |
| Browser console errors | None |
| GitHub Actions run `30622799251` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M2 boundaries:

- Acquisition is an explicit CLI action, not a queued ingestion job.
- The Manifest catalog is intentionally limited to the vertical-slice dataset.
- PostgreSQL does not yet persist document, relation, job, or failure state.
- MinIO P0 assumes one controlled ingestion writer per source document.
- The API streams PDF content; PDF.js rendering and page highlighting are not present.
- The ResearchAnswer remains deterministic and performs no retrieval or model call.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## M3 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 43 tests passed |
| OpenAPI and TypeScript regeneration stability | Passed; generated file hashes unchanged |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed; image contains PyMuPDF `1.28.0` and parser config |
| `docker compose up -d --wait --wait-timeout 360` | Passed; all six services healthy/running |
| Local parse | `STORED`, then `ALREADY_PRESENT` |
| MinIO parse | `STORED`, then `ALREADY_PRESENT` |
| Real Apple DocumentIR | 121 pages, 2,139 text Blocks, 910,348 bytes |
| Real Apple DocumentIR SHA-256 | `27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d` |
| Citation locator regression | PDF 22, pageIndex 21, printed 19, Block `...p0022_b0027`, two normalized Rects |
| Parse API through MinIO | `200 PARSED`, exact parser/config identity and IR Hash |
| PDF Range API through MinIO | `206`, correct `Content-Range`, `%PDF-` prefix |
| Desktop browser interaction | Passed |
| Desktop horizontal overflow | None; document width stayed within viewport |
| Browser console errors | None |
| GitHub Actions run `30628816733` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M3 boundaries:

- PyMuPDF is the only implemented parser; MinerU, OCR, Docling, table reconstruction,
  page images, and VLM fallback are intentionally absent.
- `parse_quality` is a deterministic structural health score, not semantic accuracy.
- PDF Page Labels are preserved only when the PDF defines a label map. The Apple file
  has no PDF label rules; printed page `19` is verified separately from the footer.
- Parser failures are machine-readable CLI outcomes but are not yet persisted as
  PostgreSQL jobs or failure history.
- The API exposes compact parse metadata, not the full 910 KB DocumentIR payload.
- PDF.js rendering and interactive BBox highlighting remain unimplemented.
- The ResearchAnswer remains deterministic Fixture data and performs no retrieval or
  model call.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## Next milestone

M4 should consume only the parser-independent DocumentIR and add deterministic,
versioned parent-child context units:

```text
DocumentIR Hash
→ structure-aware parent boundaries
→ smaller child retrieval units
→ stable parent/child IDs
→ chunk configuration version
→ chunk regression and coverage checks
```

Embedding and Elasticsearch indexing should remain a later, separately measurable
slice rather than being mixed into the first Chunk contract.
