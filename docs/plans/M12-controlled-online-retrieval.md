# M12 Controlled Online Retrieval

## Objective

Turn the frozen M10/M11 retrieval evidence into a bounded online query path
without changing any M7–M11 artifact, metric, gate, or decision.

```text
bounded user query
→ deterministic safety/entity/time router
→ hard metadata filters
→ selected Qwen query embedding
→ SmartCN BM25 + Dense HNSW
→ application-layer RRF
→ reranker disabled by the M11 decision
→ Child validation and deduplication
→ Parent/neighbor expansion
→ deterministic ContextPack
```

M12 does not generate an answer, run an Agent tool, resolve document relations,
or execute a multimodal model.

## Scope

- `POST /api/v1/retrieval/query`;
- AAPL/Apple and NVDA/NVIDIA only;
- explicit clarification when the company is absent or ambiguous;
- refusal for investment-advice and stock-prediction requests;
- `text_rag` and bounded `temporal_rag` routes;
- `agentic_mixed` and `multimodal` are classified but deferred;
- ISO/Chinese absolute dates, `as of`/`截至`, `latest`/`最近一次`, and
  `去年` normalization;
- identical hard filters for BM25 and Dense;
- M10 Top-K/RRF parameters reused through a new M12 Config;
- Qwen ONNX Runtime loaded lazily in the API and verified before use;
- missing or drifted Runtime fails closed with HTTP 503;
- no BGE/Qwen Cross-Encoder Runtime is loaded;
- deterministic ContextPack with Evidence IDs, Parent groups, neighbors,
  coverage, and Unicode Budget Units;
- online Retrieval/Context Inspector in the React workbench.

## Integrity boundaries

1. M7 Corpus and Batch Report fingerprints must match the M12 Config.
2. M8 selected Qwen Config and local Runtime fingerprint must match.
3. M9 index Config, physical index, full Child set, and Alias must remain valid.
4. M10 frozen Report remains unchanged and must still recommend RRF.
5. M11 frozen Report remains unchanged and must still say
   `NO_RERANKER_PASSED`.
6. Search hits are revalidated against immutable ChunkSets and Manifests.
7. A model-generated URL, page, quote, Chunk ID, date, or score is impossible:
   M12 performs no answer-model call and all provenance is server-owned.

## Failure states

| State | Behavior |
|---|---|
| Missing company | `CLARIFICATION_REQUIRED`; no embedding or search |
| Multiple companies | `CLARIFICATION_REQUIRED`; no embedding or search |
| Investment advice/prediction | `REFUSED`; no embedding or search |
| Agent/multimodal route | `ROUTE_DEFERRED`; no embedding or search |
| No applicable filing | `CLARIFICATION_REQUIRED`; no embedding or search |
| Runtime missing/drifted | HTTP 503 |
| Elasticsearch unavailable | HTTP 503 |
| Artifact/index/hit identity drift | HTTP 500 |
| No ranked evidence | completed retrieval with explicit missing coverage |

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
docker compose up -d --build --wait --wait-timeout 420
```

Browser acceptance must execute at least one AAPL and one NVDA arbitrary
question, inspect all three lanes and one ContextPack, exercise clarification
and refusal, and confirm no console error or horizontal overflow.
