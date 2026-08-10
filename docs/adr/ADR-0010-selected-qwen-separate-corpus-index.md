# ADR-0010: Publish the selected Qwen vectors through a separate corpus index

- Status: Accepted
- Date: 2026-08-03
- Deciders: AlphaLens project
- Related: M8 selection report, M9 index foundation

## Context

M5 proved Elasticsearch Mapping and Alias mechanics with deterministic,
non-semantic Fixture vectors for one Apple filing. M8 later selected
`qwen3-embedding-0.6b` from a frozen BGE/Qwen comparison, but intentionally did
not publish an index.

Reusing the M5 physical index or Alias would erase the distinction between:

- a historical infrastructure Fixture;
- the measured M8 candidate;
- a corpus-wide index;
- a future product retrieval path.

The selected Qwen vectors already exist as immutable, per-document, Hash-verified
M8 caches for all 2,610 canonical Children.

## Decision

M9 will:

1. keep the M8 Config, Report, Run ID, candidate metrics, and freeze commit
   immutable;
2. define a separate committed Qwen foundation EmbeddingConfig;
3. revalidate the exact M8 Qwen Runtime Manifest and all ten vector artifacts;
4. record those artifacts in a compact canonical corpus embedding Manifest;
5. publish a new identity-derived Elasticsearch physical index containing all
   2,610 Children;
6. use the separate Alias `alphalens_filings_foundation_current`;
7. leave `alphalens_documents_current` and the M5 Fixture index untouched;
8. expose a read-only API that cross-validates compact reports and live
   Elasticsearch state;
9. keep product retrieval disabled until a real query path and retrieval Eval
   exist.

The index identity binds the Corpus, corpus embedding Manifest, foundation
EmbeddingConfig, IndexConfig, and complete Child ID set.

## Consequences

### Positive

- Model selection and index publication remain independently auditable.
- The historical M5 Fixture remains an honest infrastructure regression.
- All ten documents share one corpus-wide search Alias.
- M10 can measure BM25, Dense, and RRF against the exact same immutable index.
- Rollback or comparison can use separate physical index identities.

### Negative

- Two index families and Aliases coexist.
- M9 depends on the ignored local Qwen Runtime and vector artifacts for rebuilds.
- The API verifies the live Mapping, Count, and Alias, while the complete Child ID
  proof remains owned by the canonical Worker publication report.

## Explicit boundaries

- `selected_model_indexed=true` does not mean product retrieval is available.
- No BM25/Dense query endpoint, Hybrid Retrieval, RRF, reranker, answer model, or
  Temporal RAG is added by this decision.
- M8 runtime throughput is not an online latency or SLA measurement.
- Production approval and retrieval-quality claims remain false.
