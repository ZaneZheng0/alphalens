# Runtime configuration

Versioned, non-secret parser, retrieval, model, data-scope, eval, and runtime
configuration lives here. Secrets belong in environment variables and must not be
committed.

Current configuration:

- `parser/pymupdf-v1.json`: exact PyMuPDF runtime identity, block-extraction behavior,
  normalized coordinate precision, and deterministic structural-quality thresholds.

Changing parser behavior requires a new `config_version`; do not silently edit a
configuration while retaining the same cache identity.
