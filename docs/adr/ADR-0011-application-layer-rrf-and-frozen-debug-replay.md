# ADR-0011: Use application-layer RRF and frozen retrieval-debug replay

- Status: Accepted
- Date: 2026-08-03
- Deciders: AlphaLens project
- Related: M10 hybrid retrieval foundation, PRD FR-020 through FR-024 and FR-081

## Context

M9 publishes the selected Qwen vectors into a verified Elasticsearch index, but
does not prove that a query path works or that Dense retrieval improves over
SmartCN BM25. M10 must expose both retrieval lanes, preserve their original
rankings, evaluate fusion, and avoid turning one small held-out observation into
a production claim.

Elasticsearch-native rank fusion would hide part of the experiment inside an
engine-specific response and make OpenSearch portability and per-lane Debug
inspection harder. Loading the Qwen Runtime in the API would also couple a
read-only audit endpoint to model weights and a CPU-heavy inference dependency.

## Decision

M10 will:

1. execute BM25 and Dense independently against the same immutable M9 Alias;
2. apply committed weighted reciprocal-rank fusion in Python;
3. persist both input rankings and every RRF contribution in a canonical report;
4. keep Metadata Filters identical across both lanes;
5. run the pinned Qwen Runtime only in the bounded Worker experiment;
6. expose report-backed, read-only Debug Case replay from the API;
7. verify the live M9 Mapping, count, and Alias before serving the report;
8. reject arbitrary online query execution until a later product-query milestone;
9. keep the fixed answer path, reranker, and production approval disabled.

## Consequences

### Positive

- BM25, Dense, and RRF remain independently inspectable and testable.
- Fusion math and tie breaking are deterministic and engine independent.
- The API image does not need model weights or ONNX inference.
- Debug output can be reproduced from committed artifacts and stable labels.
- A later retriever can replace Elasticsearch without changing the fusion contract.

### Negative

- The Worker must enrich Elasticsearch hits from canonical ChunkSets for exact
  source-span evaluation.
- Frozen replay is not an arbitrary online search endpoint.
- The report is larger because all three rankings and fusion contributions are
  retained.
- Real online latency remains unmeasured until the product-query path is enabled.

## Explicit boundaries

- `hybrid_retrieval_evaluated=true` does not imply production approval.
- A frozen report replay must be labelled separately from a live query.
- Held-out NVIDIA labels cannot tune M10 parameters after the freeze.
- Reranking, Context Compiler, generated answers, and Temporal RAG remain later
  milestones.

