# AlphaLens Eval artifacts

This directory contains committed, public-data evaluation artifacts. Runtime source
PDFs, DocumentIR, ChunkSet, EmbeddingSet, and model weights remain outside Git.

## Layout

```text
gold/finance-hard-negative-foundation-v1.json
  Canonical 20-case development Dataset with stable Block spans.

gold/temporal-repurchase-heldout-foundation-v1.json
  Canonical 16-case multi-document Dataset with Apple development and NVIDIA
  held-out cases.

runs/lexical-bm25-smoke-v1.json
  Canonical non-production lexical BM25 smoke report.

gold/single-agent-tools-foundation-v1.json
  Canonical 12-case M14 planner and typed-tool contract Dataset.

runs/single-agent-tools-foundation-v1.json
  Canonical M14 Agent Eval and cancellation/replay acceptance report.

gold/structured-answer-validation-foundation-v1.json
  Canonical ten-case M15 valid/adversarial answer-validation Dataset.

runs/structured-answer-validation-foundation-v1.json
  Canonical M15 Answer Eval and fail-closed validation report.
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

## M7 temporal held-out Dataset

The M7 Dataset:

- binds to all ten documents in the canonical temporal corpus;
- contains 8 Apple `development` and 8 NVIDIA `held_out` cases;
- contains 21 Required Evidence spans and 16 typed Hard Negatives;
- contains 12 English and 4 Chinese questions;
- uses company and event-chain isolation;
- verifies every label against exact DocumentIR text and current
  `parent-child-filings-v2` Child coverage;
- keeps every Hard Negative independently rankable from referenced Evidence;
- remains `production_candidate_selection_eligible = false`;
- does not claim an adversarial split or candidate-model result.

Verified Dataset fingerprint:

```text
3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d
```

Revalidate after the ten local corpus artifacts exist:

```powershell
uv run python scripts/validate_m7_temporal_foundation.py
```

Held-out NVIDIA labels must not be used to tune prompts, Chunk parameters,
retrieval weights, thresholds, or model-selection policy.

## M14 Single Agent Dataset and report

The M14 acceptance set:

- contains 6 Apple development and 6 NVIDIA held-out Cases;
- covers execute, direct-retrieval, clarification, refusal, and deferred-route
  outcomes;
- freezes exact tool names and exact argument previews for five executable
  event-return Cases;
- checks one-, two-, and three-session windows;
- rejects unsupported benchmarks and over-limit windows;
- verifies cancellation after search starts, immutable completed tool calls,
  Snapshot recovery, ordered replay, and no duplicate tool execution;
- evaluates no LLM, live market provider, multimodal model, or arbitrary tool.

Revalidate:

```powershell
uv run python scripts/validate_m14_single_agent.py
```

The `--write` flag is reserved for deliberate artifact regeneration before
freezing new identities.

## M15 Structured Answer Dataset and report

The M15 acceptance set:

- contains 5 Apple development and 5 NVIDIA held-out Cases;
- accepts two deterministic valid answers;
- rejects unknown Evidence, missing Citation, wrong percentage, unsupported
  number, wrong currency, future date, and provider-owned locator injection;
- validates server-owned Citation resolution and zero unvalidated answer deltas;
- evaluates no cloud/local generative model or semantic-entailment judge;
- preserves the M14 Agent Config and market snapshot identities;
- does not claim a third-company final test or production approval.

Frozen identities:

```text
Dataset 72067fd920003298482dcf56f64083184c5740cc46005a0e4698fb9869776187
Report  896e45a96108ab6b5ba8efb3b367a3735c1cb50a2243122ce96fe37f0adff3e6
Run ID  6dc235830b80ab9f13ff69ca09560fdb14d1279711c6fe5f4b82293b3160219f
```

Revalidate:

```powershell
uv run python scripts/validate_m15_answer_validation.py
```

The `--write` flag is reserved for a deliberate reviewed regeneration and must
not be used as a normal verification command.
