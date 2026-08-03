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
