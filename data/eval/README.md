# AlphaLens Eval artifacts

This directory contains committed, public-data evaluation artifacts. Runtime source
PDFs, DocumentIR, ChunkSet, EmbeddingSet, and model weights remain outside Git.

## Layout

```text
gold/finance-hard-negative-foundation-v1.json
  Canonical 20-case development Dataset with stable Block spans.

runs/lexical-bm25-smoke-v1.json
  Canonical non-production lexical BM25 smoke report.
```

## Dataset boundary

The M6 Dataset:

- uses only Apple Inc. 2024 Form 10-K;
- contains 16 English and 4 Chinese questions;
- contains one required evidence span and one annotated Hard Negative per case;
- binds labels to `document_id`, stable `block_id`, page, and exact character range;
- keeps each Hard Negative outside the covering Child set of its referenced Evidence;
- places every case in `development`;
- is not eligible for production embedding-model selection;
- is not the PRD's eventual 200-case Gold Dataset.

## Re-author from exact local artifacts

After the canonical Apple DocumentIR and ChunkSet exist locally:

```powershell
$documentIr = (
  Get-ChildItem -Recurse -File `
    data/raw/documents/document_apple_2024_10k/derived/document-ir |
  Where-Object { $_.Name -notlike '*.metadata.json' }
).FullName

$chunkSet = (
  Get-ChildItem -Recurse -File `
    data/raw/documents/document_apple_2024_10k/derived/chunk-set |
  Where-Object { $_.Name -notlike '*.metadata.json' }
).FullName

uv run python scripts/author_m6_gold_dataset.py `
  --document-ir $documentIr `
  --chunk-set $chunkSet `
  --output data/eval/gold/finance-hard-negative-foundation-v1.json
```

The command fails if a source Hash, Block, page, exact span, or current Child coverage
does not match, or if a Hard Negative shares a covering Child with its referenced
Evidence and therefore cannot be ranked independently.

## Re-run the lexical smoke baseline

```powershell
uv run python -m alphalens_eval `
  --dataset data/eval/gold/finance-hard-negative-foundation-v1.json `
  --config configs/eval/lexical-bm25-smoke-v1.json `
  --document-ir "document_apple_2024_10k=$documentIr" `
  --chunk-set "document_apple_2024_10k=$chunkSet" `
  --executed-on 2026-08-02 `
  --output data/eval/runs/lexical-bm25-smoke-v1.json
```

The committed report is explicitly:

```text
purpose = PIPELINE_SMOKE
production_retriever = false
semantic_model_used = false
production_candidate_models_evaluated = false
retrieval_quality_claimable = false
selection_eligible_dataset = false
```

Do not use its aggregate metrics as production RAG or public quality claims.
