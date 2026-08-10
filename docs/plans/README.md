# Execution plans

Use this directory for multi-step implementation plans that outlive one implementation cycle. Plans must reference acceptance criteria and include verification commands.

## Plans

- `PROJECT-COMPLETION-ROADMAP.md`: requirement-by-requirement M16 baseline
  audit and the frozen M17-M23 path to the complete PRD.
- `M1-fixture-vertical-slice.md`: deterministic Web → API → ResearchAnswer →
  Citation contract using one public filing fixture.
- `M2-document-foundation.md`: versioned manifest, controlled acquisition,
  immutable object storage, and document content API.
- `M3-document-ir.md`: deterministic PDF preflight, canonical DocumentIR, and
  parser-derived artifact storage.
- `M4-parent-child-chunking.md`: deterministic structure-aware Parent-Child context
  units and source traceability.
- `M5-embedding-index-foundation.md`: gated embedding candidates, deterministic
  fixture vectors, and versioned Elasticsearch index publication.
- `M6-gold-retrieval-eval.md`: stable-evidence finance Dataset, Hard Negatives,
  deterministic retrieval metrics, lexical smoke baseline, and Eval audit UI.
- `M7-temporal-corpus-foundation.md`: ten-filing, two-company temporal corpus,
  company-held-out split, relation contracts, and batch acquisition/parse/chunk.
- `M8-embedding-model-selection.md`: pinned BGE-M3/Qwen3 candidate comparison,
  ONNX CPU runtime, full-corpus dense Eval, and a non-production selection gate.
- `M9-qwen-index-foundation.md`: promote the selected Qwen vector artifacts into a
  verified corpus-wide Elasticsearch index while keeping product retrieval disabled.
- `M10-hybrid-retrieval-foundation.md`: run real SmartCN BM25 and selected-Qwen
  Dense retrieval against the M9 Alias, fuse them with application-layer RRF, and
  expose a validated frozen Debug replay.
- `M11-cross-encoder-reranker-foundation.md`: compare pinned BGE/Qwen
  Cross-Encoders on the immutable M10 RRF Top-30 pool and select only through a
  pre-registered non-regression gate.
- `M12-controlled-online-retrieval.md`: execute bounded arbitrary AAPL/NVDA
  SmartCN BM25, selected-Qwen Dense, application RRF, and ContextPack online.
- `M13-temporal-as-of-resolution.md`: resolve current/prior Filing scope and
  source-backed `PROGRESSES` paths before retrieval.
- `M14-single-agent-typed-tools-sse.md`: run one bounded explicit Agent state
  machine with four typed tools, deterministic event returns, cancellation,
  replayable SSE, and frontend flight-recorder state.
- `M15-answer-generation-validation.md`: convert validated document and
  calculation Evidence into a structured ResearchAnswer through a
  provider-neutral Adapter, fail-closed Citation/Numeric/Temporal Validators,
  server-owned source resolution, and one atomic answer event.
- `M16-pdf-citation-navigator.md`: connect validated document Citations to a
  route-restorable PDF.js page viewer with normalized BBox overlays and a
  separate calculation-Evidence ledger.
- `M17-durable-task-job-execution.md`: move Task/Event/Tool/Job state to
  PostgreSQL and execute through an independent leased Worker with bounded
  recovery.
- `M18-research-controls-sql-market-chart.md`: add structured QueryBundle
  controls, a privilege-separated PostgreSQL market Tool, event-window chart,
  Task lineage, rerun, and failed-step retry.
- `M19-correction-aware-temporal-rag.md`: add a real TransUnion original /
  amendment / supplement chain, field-level effective-value resolution,
  conflict disclosure, and synchronized old/new PDF Evidence.
- `M20-selective-multimodal-evidence.md`: add text-first selective visual
  routing, immutable page/chart/table Artifacts, exact Cell validation,
  explicit failure fallback, and AC-04 acceptance.
- `M21-final-corpus-and-isolated-split.md`: scale to 123 immutable documents,
  31 company/event-isolated chains, 35 frozen market calculations, 200
  stable-Evidence Cases, a sealed final holdback, and an independent selected-
  Qwen final index.
- `M22-unified-eval-security-performance.md`: unify quality reports, ablations,
  Bad Cases, measured performance/recovery, local Guest/Admin security, and
  immutable Trace observability.
- `M23-product-operations-and-final-delivery.md`: add the protected document
  inventory and bounded operations ledger, then finish architecture, demo,
  project highlights, technical design Q&A, non-claim, and final acceptance deliverables.
