# Evaluation records

This directory records the human-readable context for committed Dataset and Eval
artifacts. Canonical machine-readable files live under `data/eval/`.

## Records

- `M6-lexical-bm25-smoke.md`
  - 20-case Apple development Dataset;
  - stable Evidence and Hard Negative labels;
  - deterministic non-production lexical metrics and failure slices.
- `M7-temporal-heldout-foundation.md`
  - ten-document Apple/NVIDIA temporal corpus;
  - company- and event-chain-isolated development/held-out Dataset;
  - exact artifact validation and explicit no-model boundary;
  - no retrieval run or quality metric is claimed.
- `M8-pinned-embedding-selection.md`
  - clean-commit, pinned ONNX CPU comparison;
  - lexical reference plus Apple development and NVIDIA held-out metrics;
  - pre-registered gate and Qwen foundation-selection decision;
  - explicit non-production and no-final-test boundaries.
- `M9-qwen-index-foundation.md`
  - selected Qwen vector-artifact revalidation;
  - corpus embedding Manifest and immutable Elasticsearch identity;
  - 2,610-Child Mapping, count, complete-ID, and Alias publication checks;
  - explicit no-product-retrieval and no-production-approval boundary.
- `M10-real-index-hybrid-retrieval.md`
  - real SmartCN BM25 and selected-Qwen Dense retrieval against the M9 Alias;
  - deterministic application-layer RRF and contribution audit;
  - development/held-out stable-Evidence metrics and failure analysis;
  - frozen Debug replay with explicit no-live-query and no-answer boundary.
- `M11-cross-encoder-reranker-selection.md`
  - pinned BGE and Qwen Cross-Encoder ONNX CPU profiles;
  - exact 960-pair token preflight and frozen M10 RRF Top-30 provenance;
  - pre-registered non-regression gate and `NO_RERANKER_PASSED` decision;
  - frozen rank-movement replay with RRF retained as the fallback.
- `M12-controlled-online-retrieval.md`
  - bounded arbitrary AAPL/NVDA query path;
  - verified Qwen query Runtime, live BM25/Dense/RRF, and ContextPack;
  - clarification, refusal, Agent-deferred, and multimodal-deferred boundaries;
  - explicit no-answer and no-production claims.
- `M13-temporal-as-of-resolution.md`
  - deterministic current/prior and future-exclusion acceptance;
  - 14 Apple/NVIDIA Cases with exact event-chain expectations;
  - evidence-backed adjacent `PROGRESSES` path and relation locator checks;
  - explicit no-correction/no-supersession/no-generalization boundary.
- `M14-single-agent-tools-sse.md`
  - 12 deterministic planner and exact typed-argument Cases;
  - Apple development and NVIDIA company-held-out coverage;
  - cancellation, Snapshot recovery, and replay-without-reexecution probe;
  - explicit no-answer/no-multimodal/no-production boundary.
- `M15-structured-answer-validation.md`
  - provider-neutral structured-answer contract and deterministic offline provider;
  - ten valid/adversarial Cases across Apple development and NVIDIA held-out;
  - fail-closed Citation, Numeric, Temporal, and locator-injection validation;
  - atomic answer completion with explicit no-model/no-production boundaries.
- `M16-pdf-citation-navigation.md`
  - URL-owned allowlisted Citation selection and refresh restoration;
  - lazy PDF.js cited-page rendering through the immutable content API;
  - normalized top-left BBox overlays, page/zoom controls, and calculation ledger;
  - rebuilt Compose, 1280px/390px, Worker MIME, and no-console-error acceptance.
- `M17-durable-task-execution.md`
  - PostgreSQL Task/Event/Tool/Job/Attempt persistence and Alembic identity;
  - independent leased Worker, bounded retry, cancellation, and idempotency;
  - real Worker kill, API restart, dual-Worker, history, and SSE recovery probes;
  - concurrent Snapshot consistency regression and explicit at-least-once boundary.
