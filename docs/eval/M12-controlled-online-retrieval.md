# M12 Controlled Online Retrieval

## Purpose

M12 converts the frozen M10/M11 retrieval evidence into a bounded arbitrary-query
path without changing any M7-M11 artifact, metric, gate, or decision.

```text
deterministic Query Router
→ hard metadata filters
→ selected Qwen query embedding
→ SmartCN BM25 + Dense HNSW
→ application RRF
→ immutable hit validation
→ Parent/neighbor Context Compiler
```

M12 stops at a server-owned ContextPack. It does not execute either failed M11
reranker, generate an answer, run an Agent tool, resolve temporal relations, or
invoke a multimodal model.

## Frozen identities

| Artifact | Identity |
|---|---|
| M12 Config | `3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4` |
| M7 Corpus | `2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4` |
| M8 Qwen Runtime | `cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67` |
| M9 physical index | `alphalens_filings_v002_ca866c030b4e` |
| M9 Alias | `alphalens_filings_foundation_current` |
| M10 Report | `19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f` |
| M11 Report | `b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de` |
| M11 decision | `NO_RERANKER_PASSED` |

The M12 validator also proves that BM25, Dense, and RRF parameters match the
frozen M10 Config exactly.

## Query boundary

- Supported companies: AAPL/Apple and NVDA/NVIDIA.
- Supported document types: Form 10-K and Form 10-Q.
- Missing or ambiguous company: `CLARIFICATION_REQUIRED`.
- Investment advice, target price, or stock prediction: `REFUSED`.
- Market-return calculation: `agentic_mixed` and `ROUTE_DEFERRED`.
- Chart/image analysis: `multimodal` and `ROUTE_DEFERRED`.
- Executable routes: `text_rag` and publication-filtered `temporal_rag`.

The Router runs before an embedding or search request. A stopped request has no
ranked lanes and no ContextPack. If a previous request already loaded Qwen into
the process, the response may honestly report that process state while still
showing zero embedding/search time for the stopped request.

## Runtime integrity

The API lazily loads only the M8-selected Qwen Embedding Runtime and verifies:

- selection and foundation Config identities;
- model and tokenizer revisions;
- canonical Runtime Manifest bytes;
- every Runtime file Hash and byte size;
- ONNX model/data and tokenizer aggregate Hashes;
- exact dependency versions and AVX2;
- `CPUExecutionProvider`;
- ONNX input/output names and dimensions;
- 1,024-dimensional finite L2-normalized output.

Missing files or identity drift return HTTP `503`. Neither M11 Cross-Encoder
Runtime is loaded.

## Local Compose acceptance

Executed on August 3, 2026 against the rebuilt six-service Compose stack.
Timings are single local request observations and are not benchmark or SLA
claims.

| Case | Status | Route | Applicable filings | BM25 / Dense / RRF | Evidence | Observed total |
|---|---|---|---:|---:|---:|---:|
| Apple arbitrary filing question | `ONLINE_RETRIEVAL_COMPLETED` | `text_rag` | 6 | 30 / 30 / 30 | 6 | 16,364.449 ms |
| NVIDIA arbitrary filing question | `ONLINE_RETRIEVAL_COMPLETED` | `text_rag` | 4 | 30 / 30 / 30 | 6 | 1,748.453 ms |
| Apple As-Of `2025-05-02` | `ONLINE_RETRIEVAL_COMPLETED` | `temporal_rag` | 4 | 30 / 30 / 30 | 6 | 1,791.900 ms |
| Missing company | `CLARIFICATION_REQUIRED` | `text_rag` | 0 | 0 / 0 / 0 | 0 | 0.607 ms |
| Investment advice | `REFUSED` | `text_rag` | 0 | 0 / 0 / 0 | 0 | 0.478 ms |
| Market-return calculation | `ROUTE_DEFERRED` | `agentic_mixed` | 0 | 0 / 0 / 0 | 0 | 0.410 ms |
| Chart request | `ROUTE_DEFERRED` | `multimodal` | 0 | 0 / 0 / 0 | 0 | 0.474 ms |

The first Apple request includes the one-time local Runtime load. The later
requests reuse the process-local verified Runtime. These values cannot support
p95/p99, concurrency, GPU, or production latency claims.

## Browser acceptance

- 1280 px viewport: live three-lane ranking, RRF contributions, and Context
  Inspector rendered; no page-level horizontal overflow.
- 390 px viewport: document width `375`; three lanes and Context Inspector
  rendered; no page-level horizontal overflow.
- Clarification and refusal states removed all lanes and Context content.
- Browser console warnings/errors: none.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
docker compose config --quiet
docker compose build web api worker
docker compose up -d --wait --wait-timeout 420
```

## Remaining boundary

M12 `temporal_rag` performs deterministic date interpretation and publication
hard filtering only. It does not traverse `PROGRESSES`, reconcile prior/current
event states, infer corrections, or generate a temporal answer. Those behaviors
require a separate frozen Temporal / As-Of milestone.
