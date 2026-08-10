# M6 Retrieval Eval Foundation: Lexical BM25 Smoke

- Executed on: 2026-08-02
- Dataset:
  `data/eval/gold/finance-hard-negative-foundation-v1.json`
- Report:
  `data/eval/runs/lexical-bm25-smoke-v1.json`
- Config: `configs/eval/lexical-bm25-smoke-v1.json`
- Purpose: `PIPELINE_SMOKE`

## Identities

```text
Dataset fingerprint:
66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0

Retriever fingerprint:
3b61aba17ebb8fa53faaf9f3e8ced9a8341ac8e8cb1b5f08a323a0a669e3e225

Run ID:
99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00
```

## Dataset

```text
Cases:                    20
Required evidence spans:  20
Annotated Hard Negatives: 20
English queries:          16
Chinese queries:           4
Split:                    development only
Source:                   one Apple 2024 Form 10-K
```

Every label was verified against the exact canonical DocumentIR and was fully covered
by at least one current M4 Child source span. Each Hard Negative was also verified to
share no covering Child with the Evidence IDs it is annotated as confusable with, so
the negative and positive can be independently ranked.

## Aggregate smoke metrics

```text
Recall@5:  0.750000
Recall@10: 0.800000
MRR:       0.561667
NDCG@10:   0.619589

Zero-hit cases: 4
Failure cases:  5
```

These numbers are real outputs of the committed lexical Adapter, but they are not
production-retrieval claims.

## Language slices

| Language | Cases | Recall@5 | Recall@10 | MRR | NDCG@10 | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| English | 16 | 0.9375 | 1.0000 | 0.702083 | 0.774486 | 0 |
| Chinese | 4 | 0.0000 | 0.0000 | 0.000000 | 0.000000 | 4 |

The Chinese failures are intentionally retained. The source filing is English and
the baseline performs no translation or semantic encoding. This provides a concrete
failure slice that motivates multilingual embedding evaluation without pre-judging
which candidate will win.

## Bad cases

- `total_net_sales_en`
  - relevant evidence first appeared at rank 6;
  - failed Recall@5 but passed Recall@10.
- `repurchase_authorization_zh`
- `r_and_d_expense_zh`
- `total_assets_zh`
- `employee_count_zh`
  - no relevant Child appeared in the top 10 lexical results.

The Hard Negative outrank rate was `0.0` for this run. This means no annotated Hard
Negative appeared before a positive result; it does not mean the Dataset is
sufficiently broad or that candidate models have passed.

## What this run proves

- Dataset and report bytes are canonical and versioned.
- Stable Block/character labels can score configuration-dependent Child results.
- Recall@5/10, MRR, NDCG@10, language slices, and failure codes are deterministic.
- The report records exact Dataset, corpus, and retriever identities.
- API and frontend can disclose a measured baseline without claiming production
  readiness.

## What this run does not prove

- BGE-M3 or Qwen3-Embedding quality;
- multilingual semantic retrieval quality;
- held-out generalization;
- Hybrid Retrieval, RRF, or reranker quality;
- answer correctness, citation correctness, latency, or cost;
- production model selection.

The candidate registry therefore remains:

```text
PENDING_HARD_NEGATIVE_EVAL
FOUNDATION_DEVELOPMENT_ONLY
selection_eligible = false
production_candidate_evaluation_completed = false
```
