# Runtime configuration

Versioned, non-secret parser, retrieval, model, data-scope, eval, and runtime
configuration lives here. Secrets belong in environment variables and must not be
committed.

Current configuration:

- `parser/pymupdf-v1.json`: exact PyMuPDF runtime identity, block-extraction behavior,
  normalized coordinate precision, and deterministic structural-quality thresholds.
- `chunking/parent-child-v1.json`: deterministic structure-aware Parent-Child
  boundaries, contextual prefix, and model-independent Unicode budget.
- `embedding/candidates-v1.json`: gated 1,024-dimensional production candidates;
  no winner is approved before finance Hard Negative Eval.
- `embedding/deterministic-fixture-v1.json`: explicitly non-production deterministic
  vectors for cache and index infrastructure tests only.
- `embedding/qwen3-embedding-0.6b-foundation-v1.json`: exact projection of the
  immutable M8 winner, pinned Runtime fingerprint, and non-production boundaries.
- `indexing/elasticsearch-v1.json`: SmartCN, dense-vector HNSW, immutable physical
  index naming, and structural publication checks.
- `indexing/elasticsearch-filings-foundation-v1.json`: separate corpus-wide M9
  Qwen index and Alias identity; product retrieval remains disabled.
- `retrieval/hybrid-retrieval-foundation-v1.json`: frozen M10 SmartCN BM25,
  selected-Qwen HNSW, application-layer RRF, held-out gate, and Debug-replay
  boundaries.
- `retrieval/controlled-online-retrieval-v1.json`: frozen M12 bounded-query
  policy, M7-M11 upstream identities, shared BM25/Dense filters, application
  RRF, Parent/Neighbor ContextPack budget, and explicit no-answer/no-Agent
  boundaries.
- `temporal/temporal-as-of-resolution-v1.json`: frozen M13 event-chain
  availability policy, current/prior selection, adjacent evidence-backed
  `PROGRESSES` traversal, and explicit no-correction/no-supersession
  boundaries.
- `eval/reranker-selection-onnx-int8-v1.json`: frozen M11 BGE/Qwen
  Cross-Encoder revisions, ONNX CPU dynamic-QInt8 Runtime, M10 RRF Top-30
  candidate pool, score contracts, tie breakers, and non-regression gate.

Changing parser, chunking, embedding, or indexing behavior requires a new version;
do not silently edit a configuration while retaining the same cache or index
identity.
