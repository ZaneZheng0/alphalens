# M6 Plan: Finance Gold Dataset and Retrieval Eval Foundation

- Status: Complete
- Date: 2026-08-02
- Branch: `feature/m6-gold-retrieval-eval`
- Base branch: `feature/m5-embedding-index-foundation`
- Related PRD sections: 11.10, 17.2, 18, 30.1, 46.2, 48.7

## Objective

Create the first auditable retrieval-evaluation vertical slice without selecting,
downloading, or claiming quality for BGE-M3 or Qwen3-Embedding-0.6B:

```text
stable DocumentIR Block evidence labels
→ finance questions and annotated Hard Negatives
→ leakage-aware development-only Dataset Manifest
→ deterministic evidence matching
→ Recall@5/10, MRR, NDCG@10
→ failure slices and run identity
→ explicitly non-production lexical BM25 smoke baseline
→ compact API and frontend Eval audit view
```

M6 proves the dataset, metric, experiment-recording, and debugging contracts needed
for later model selection. It does not turn the M5 deterministic fixture vectors
into semantic embeddings and does not approve a production retriever.

## Why this milestone is split from model selection

Running candidate models before the label and metric contracts are stable would make
the experiment difficult to reproduce and easy to overfit. Installing Torch,
Transformers, Sentence Transformers, model weights, and tokenizers also creates a
large runtime decision that is outside the current approved dependency boundary.

M6 therefore freezes the evaluation harness first. A later explicitly approved
milestone can pin model and tokenizer revisions, run the same cases, and compare
candidates without changing the Gold labels or metric definitions.

## Dataset scope

The committed `finance-hard-negative-foundation-v1` dataset contains 20 manually
audited cases from the public Apple 2024 Form 10-K vertical slice.

The cases intentionally cover:

- authorization versus actual spend;
- annual versus quarterly values;
- current versus prior-period values;
- similarly named financial metrics;
- regional versus company-wide values;
- amount versus explanation questions;
- English and Chinese query slices.

Each case records:

```text
case ID
question and language
query type and tags
split
leakage group and optional near-duplicate group
relevant document IDs
required stable evidence
annotated Hard Negatives
annotation rationale
```

Required evidence and Hard Negatives bind to:

```text
document_id
block_id
page_index / page_number
exact character range
exact evidence span
```

They never bind directly to a configuration-dependent `chunk_id`.

## Split and leakage boundary

The current public corpus contains only one company and one annual report. It cannot
support an honest company-, event-chain-, or document-held-out test split.

Therefore:

- all M6 cases are `development`;
- the manifest is explicitly
  `development_only_single_document_fixture`;
- the dataset is not eligible for final production-candidate selection;
- validation rejects leakage groups or near-duplicate groups that cross splits;
- synthetic tests prove held-out leakage detection for future multi-document data.

Held-out and adversarial production-selection sets require additional companies,
documents, and event chains. M6 must not describe the current 20 cases as the PRD's
eventual 200-case Gold Dataset.

## Stable evidence matching

A retrieved Child matches a Gold evidence label only when:

1. the `document_id` matches;
2. one Child source span references the same stable `block_id`;
3. that source span fully contains the Gold character range.

This allows Chunk configuration experiments while keeping labels stable. A Chunk ID
may change, but a correct Child still receives credit if it covers the labeled
DocumentIR evidence.

Hard Negative matching uses the same rule. This makes failures such as “actual
repurchase spend outranked the authorization amount” directly inspectable.

## Metrics

M6 implements deterministic, dependency-free retrieval metrics:

- Evidence Recall@5;
- Evidence Recall@10;
- MRR;
- NDCG@10 using committed relevance grades;
- Hard Negative outrank rate;
- per-language, per-query-type, and per-tag slices.

Metric rules:

- Recall counts unique required evidence labels covered in the top K.
- MRR uses the rank of the first result that covers any required evidence.
- NDCG assigns each result the maximum grade among newly covered evidence labels;
  once a label contributes, duplicate results receive no additional grade.
- Duplicate retrievals cannot repeatedly earn relevance credit.
- Aggregate metrics are macro averages across cases.
- Empty-result cases contribute zero rather than being silently excluded.

## Lexical smoke baseline

The baseline is a deterministic in-process BM25-style adapter over canonical M4
Child `contextualized_content`.

It uses:

- Unicode NFKC normalization;
- case-folded Latin word tokens;
- deterministic CJK unigram/bigram tokens;
- a versioned minimal English stop-word profile;
- committed `k1`, `b`, and `top_k`;
- score-descending, Chunk-ID-ascending tie breaking.

The baseline:

```text
production_retriever = false
semantic_model_used = false
production_candidate_models_evaluated = false
retrieval_quality_claimable = false
purpose = PIPELINE_SMOKE
```

Its metrics are useful for validating the Eval pipeline and exposing language or
Hard Negative failures. They must not be used as AlphaLens production RAG quality or
public quality metrics.

## Run identity and report

Every report records:

- Dataset ID, version, fingerprint, and split policy;
- source DocumentIR and ChunkSet identities;
- retriever config and fingerprint;
- metric definitions and cutoffs;
- ordered per-case ranked results;
- aggregate metrics and slices;
- failure classifications;
- explicit capability disclosures.

The deterministic run ID hashes the complete experiment inputs and ordered results.
The report is canonical UTF-8 JSON and is validated before the API exposes it.

## API

Add:

```text
GET /api/v1/evaluations/retrieval/foundation
```

The endpoint returns a compact read-only audit projection:

- Dataset identity and scope;
- case, language, split, and Hard Negative counts;
- stable-evidence and leakage-policy status;
- lexical smoke metrics;
- language slices and failed-case count;
- production-candidate gate state;
- limitations and non-claimable flags.

It does not execute arbitrary Eval jobs, accept paths, expose full labels, or proxy
search-engine queries.

## Frontend

Add an `Eval foundation` card to the Evidence Folio.

The card shows:

- `FOUNDATION_READY`;
- Dataset version and fingerprint fragment;
- case and Hard Negative counts;
- Recall@5/10, MRR, and NDCG@10;
- English versus Chinese slice behavior;
- stable Block/Evidence labeling;
- development-only and model-not-run disclosures.

This card is an explainability feature, not a leaderboard.

## Candidate registry transition

M5 recorded that no Gold Dataset existed. M6 changes the candidate gate to:

```text
gold_dataset_available = true
gold_dataset_status = FOUNDATION_DEVELOPMENT_ONLY
selection_eligible = false
production_candidate_evaluation_completed = false
selection_status = PENDING_HARD_NEGATIVE_EVAL
```

The registry pins the Dataset ID, version, and fingerprint. This is a documented
public-contract change and must be reflected in API schemas, generated TypeScript,
tests, UI copy, ADR, and status documentation.

## Failure paths

Tests must cover:

- invalid or non-canonical Dataset JSON;
- duplicate Case, Evidence, or Hard Negative IDs;
- evidence span mismatch with DocumentIR;
- source document or artifact Hash mismatch;
- same leakage or near-duplicate group crossing splits;
- Hard Negative identical to positive evidence;
- Hard Negative sharing current Child coverage with referenced evidence;
- ChunkSet identity mismatch;
- evidence spanning no retrieved Child;
- duplicate retrieved evidence credit;
- empty retrieval result;
- deterministic BM25 ordering;
- invalid or non-canonical report;
- Dataset/report fingerprint drift;
- API missing/corrupt Dataset or report;
- frontend API failure and capability disclosure.

## Implementation sequence

1. Add this plan and ADR.
2. Implement strict Dataset, evidence, Hard Negative, split, and canonical contracts.
3. Implement DocumentIR and ChunkSet label validation.
4. Add the 20-case public development Dataset.
5. Implement deterministic evidence matching and retrieval metrics.
6. Implement the lexical BM25 Adapter and versioned config.
7. Add Eval CLI, canonical run report, slices, and failure records.
8. Run the real Apple ChunkSet and commit the verified smoke report.
9. Update the embedding-candidate Dataset gate.
10. Add compact API and frontend audit view.
11. Regenerate OpenAPI and TypeScript contracts.
12. Run unit, API, frontend, Docker, real-artifact, and browser verification.
13. Update README and `docs/STATUS.md`.

## Non-goals

- downloading or running BGE-M3 or Qwen3-Embedding-0.6B
- selecting a production embedding model
- Torch, Transformers, Sentence Transformers, CUDA, or GPU support
- using M5 deterministic fixture vectors for relevance evaluation
- product BM25, Dense, Hybrid, RRF, or reranking query APIs
- held-out model-selection claims from one company or one document
- answer generation, Citation Eval, Agent Eval, or multimodal Eval
- paid live-model tests
- PostgreSQL experiment history or distributed Eval jobs
- GraphRAG, agents, Deep Research, or arbitrary execution tools

## Definition of done

- Dataset bytes are canonical and have a stable fingerprint.
- Every committed evidence and Hard Negative span is verified against the real
  DocumentIR.
- Every Hard Negative can be ranked independently from its referenced Evidence under
  the current ChunkSet.
- Split validation prevents leakage groups from crossing splits.
- Metrics match hand-calculated synthetic regressions.
- The lexical baseline is deterministic and never reads Gold labels while ranking.
- The real 20-case report can be regenerated from the canonical Apple ChunkSet.
- API and UI expose the exact non-production boundary.
- Candidate models remain unselected and unevaluated.
- All required repository checks and real-service verification pass.

## Verified outcome

Verified locally on 2026-08-03:

- the canonical Dataset contains 20 development cases, 20 required Evidence spans,
  and 20 typed Hard Negatives;
- all 40 labels match the exact Apple DocumentIR text and current Child coverage;
- every Hard Negative is separated from its referenced Evidence under
  `parent-child-v1`, so all 20 negatives can be ranked independently;
- Dataset regeneration and lexical-report regeneration are byte-identical to the
  committed artifacts;
- Dataset fingerprint:
  `66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0`;
- Eval run ID:
  `99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00`;
- Recall@5 `0.75`, Recall@10 `0.80`, MRR `0.561667`, and NDCG@10
  `0.619589`;
- English Recall@10 is `1.0`; Chinese Recall@10 is `0.0`, retained as an
  explicit lexical cross-language failure slice;
- API returned `200 FOUNDATION_READY` with Dataset, report, and candidate-registry
  identities cross-verified;
- desktop and 390px browser checks passed, with no horizontal overflow or browser
  console warnings/errors;
- frontend lint, typecheck, 3 tests, and production build passed;
- Ruff, Pyright, and all 93 Python tests passed;
- OpenAPI/TypeScript regeneration, Docker Compose validation, and a complete
  six-service rebuild passed.
- Draft PR CI run `30758972025` passed Frontend, Python, Contract drift, and
  Docker Compose.

The result remains a development-only Eval foundation. It does not approve or report
quality for BGE-M3, Qwen3-Embedding-0.6B, Hybrid Retrieval, or reranking.
