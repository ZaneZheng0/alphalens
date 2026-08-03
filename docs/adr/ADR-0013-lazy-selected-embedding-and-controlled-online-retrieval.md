# ADR-0013: Lazy selected embedding and controlled online retrieval

- Status: Accepted
- Date: 2026-08-03

## Context

M10 proved a real SmartCN BM25, selected-Qwen Dense, and application-layer RRF
path in a bounded Worker experiment. M11 evaluated two Cross-Encoders and
selected neither. The API still replayed frozen reports and did not execute an
arbitrary query.

Loading every model at API startup would make health depend on local model
files, waste memory for rejected rerankers, and blur the difference between a
frozen experiment and an online capability. Searching the entire two-company
corpus when an entity is absent would also create an unsafe and hard-to-explain
product behavior.

## Decision

1. Add a separate `controlled-online-retrieval-v1` Config. It references, but
   never modifies, the frozen M7–M11 identities.
2. Classify and normalize queries with deterministic rules before any model or
   search call.
3. Require exactly one supported company. Missing or ambiguous entities produce
   an explicit clarification state.
4. Keep investment advice and stock prediction outside the product boundary.
5. Load only the M8-selected Qwen Embedding Runtime, lazily on the first
   executable query.
6. Revalidate Runtime Manifest bytes, file Hashes/sizes, model and tokenizer
   revisions, dependency versions, AVX2, ONNX provider, inputs, and outputs.
7. Treat Runtime absence or drift as a closed HTTP 503 failure. API startup and
   liveness remain available.
8. Execute BM25 and Dense with identical hard filters and fuse them in the
   application with the M10 RRF parameters.
9. Do not load or execute either M11 reranker. The online response records the
   frozen `NO_RERANKER_PASSED` decision and RRF fallback.
10. Compile a deterministic ContextPack from server-owned ChunkSets:
    deduplicate, expand Parent/neighbor context, group Evidence, enforce a
    Unicode Budget Unit limit, and assign Citation IDs.
11. M12 stops before answer generation, Agent tools, relation/version
    resolution, PDF rendering, or multimodal inference.

## Consequences

- The first executable request pays a one-time Qwen Runtime load cost.
- Runtime files remain local/read-only and are not added to Git or the image.
- Tests use fake embedders and search backends; paid/live model calls are not
  required.
- The API can report healthy while online retrieval correctly returns 503
  because a required local Runtime is unavailable.
- AAPL/NVDA are an intentional bounded demo corpus, not a general-company
  search product.
- M12 online timings are observations, not p95/p99, concurrency, GPU, or SLA
  claims.
