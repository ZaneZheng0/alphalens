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
- `indexing/elasticsearch-v1.json`: SmartCN, dense-vector HNSW, immutable physical
  index naming, and structural publication checks.

Changing parser, chunking, embedding, or indexing behavior requires a new version;
do not silently edit a configuration while retaining the same cache or index
identity.
