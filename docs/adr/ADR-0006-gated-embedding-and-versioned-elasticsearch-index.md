# ADR-0006: Gate Production Embeddings and Publish Versioned Elasticsearch Indexes

- Status: Accepted
- Date: 2026-08-02
- Owners: AlphaLens
- Related PRD sections: 30, 35.7, 40, 43, 45, 48.1

## Context

M4 produces canonical Child contexts, but the PRD keeps BGE-M3 and
Qwen3-Embedding-0.6B as candidates whose final selection must be decided by a
finance-domain Hard Negative Eval. No Gold Dataset or approved model revision exists
yet.

The project still needs to prove the infrastructure contracts that a later selected
model will rely on:

- deterministic embedding inputs and cache identity;
- vector dimensionality and serialization;
- Elasticsearch SmartCN and dense-vector mappings;
- immutable physical indexes;
- integrity checks and atomic alias publication;
- frontend-visible audit state.

Selecting a model without Eval would create an unsupported project claim. Waiting to
build all index infrastructure until Eval exists would hide important engineering and
operational risks.

## Options considered

### Select BGE-M3 now

This provides a mature multilingual baseline, but it would make a production decision
before AlphaLens has measured finance-domain Hard Negatives. It also adds a large
model runtime and tokenizer dependency prematurely.

### Select Qwen3-Embedding-0.6B now

This provides a newer candidate and an instruction-oriented path, but has the same
unmeasured domain-fit problem and would silently convert a PRD candidate into a
claimed winner.

### Skip embeddings and index only BM25 fields

This would validate SmartCN and lexical indexing but would postpone dense-vector
mapping, vector cache identity, dimension checks, and bulk payload behavior.

### Use an explicitly non-semantic deterministic fixture vector

Keep production candidates gated, generate stable normalized vectors solely for
infrastructure tests, and disclose that no semantic or retrieval quality has been
evaluated.

## Decision

Adopt a gated two-layer design:

1. Keep BGE-M3 and Qwen3-Embedding-0.6B in a committed candidate registry with
   selection status `PENDING_HARD_NEGATIVE_EVAL`.
2. Use a separately configured `deterministic_fixture` embedder for M5
   infrastructure validation.

The fixture embedder:

- consumes only exact contextualized Child content;
- produces 1,024-dimensional L2-normalized vectors from a versioned SHA-256 counter
  algorithm;
- is deterministic across processes and platforms;
- is marked `production_model = false`;
- is marked `semantic_quality_evaluated = false`.

Elasticsearch uses:

- exact server family 8.x with the `analysis-smartcn` plugin;
- `smartcn` for text fields;
- an indexed 1,024-dimensional cosine `dense_vector` with HNSW;
- strict mappings and identity-rich mapping `_meta`;
- immutable identity-derived physical index names;
- `alphalens_documents_current` as the stable alias;
- application-controlled atomic alias updates.

The publication gate verifies plugin, mapping metadata, count, the complete expected
Child ID set, and final alias target. It does not claim relevance quality.

## Rationale

- Candidate gating preserves the PRD's evidence-based model-selection decision.
- The deterministic fixture validates engineering behavior without paid calls, model
  downloads, GPU requirements, or non-reproducible outputs.
- Keeping fixture and production identities separate prevents accidental promotion.
- SmartCN and dense-vector mappings exercise the selected Elasticsearch architecture.
- Immutable physical indexes make rollback and comparison explainable.
- Application-owned aliases avoid version-specific retrieval-fusion coupling.
- Exact count and ID-set checks detect partial bulk writes before publication.
- Mapping `_meta` makes runtime index identity inspectable by the API and frontend.

## Consequences

### Positive

- Embedding and index artifacts are reproducible and content addressed.
- The system can demonstrate local/MinIO cache behavior and Elasticsearch publication.
- A later model adapter can replace the fixture without changing downstream contracts.
- The frontend can explain exactly what has and has not been validated.
- Index replacement is atomic and old physical indexes remain available for rollback.

### Negative

- Fixture vectors have no semantic meaning and cannot support quality claims.
- Canonical JSON vectors are larger than a production binary or columnar cache.
- API integrity inspection performs exact ID checks suitable for the current small
  fixture but not a large corpus.
- PostgreSQL does not yet persist index jobs, aliases, failures, or publication history.
- Interrupted physical indexes require manual operational cleanup.

### Operational impact

- API and Worker load the same candidate, embedding, chunk, parser, and index configs.
- The Python runtime adds the official Elasticsearch 8.19 client.
- Compose builds an Elasticsearch 8.19.0 image with `analysis-smartcn`.
- Worker embedding and indexing remain explicit CLI actions.
- API exposes read-only server-owned index audit state; it does not proxy arbitrary
  Elasticsearch requests.

## Revisit when

- a versioned finance Hard Negative dataset exists;
- BGE-M3 and Qwen3-Embedding-0.6B are evaluated with pinned model/tokenizer revisions;
- a production model is approved;
- corpus size makes set-level JSON caches or API-wide exact ID checks inefficient;
- PostgreSQL job/index history is implemented;
- Hybrid Retrieval, RRF, reranking, and Gold Dataset gates are introduced.
