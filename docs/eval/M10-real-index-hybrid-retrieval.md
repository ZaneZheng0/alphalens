# M10 Real-Index Hybrid Retrieval Evaluation

- Status: Completed
- Executed on: 2026-08-03
- Experiment commit: `74d0c705db1e8c16909a0c96059e81798eba5b81`
- Config: `configs/retrieval/hybrid-retrieval-foundation-v1.json`
- Canonical report: `data/eval/runs/hybrid-retrieval-foundation-v1.json`

## Purpose

M10 measures the first real retrieval path against the immutable M9
Elasticsearch Alias. It compares SmartCN BM25, the selected Qwen Dense retriever,
and application-layer reciprocal-rank fusion without enabling an arbitrary online
query or generated-answer path.

```text
frozen 16-Case temporal Dataset
→ hard company Metadata Filter
→ SmartCN BM25 Top 30
→ pinned Qwen QInt8 query embedding
→ HNSW Dense Top 30
→ application-layer RRF, k=60
→ stable Evidence / Hard Negative evaluation
```

## Frozen identities

```text
Retrieval Config fingerprint:
7ca82b05dadfdcd7858f2d71c89157c8882e18a92986af68ed39ab7ac977751d

Report fingerprint:
19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f

Run ID:
17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2

M9 Index identity:
ca866c030b4ea595b1e09537f6d3ad47d8f76183123ee6ddf0d03be81d738a37

Physical index:
alphalens_filings_v002_ca866c030b4e

Alias:
alphalens_filings_foundation_current
```

The run covers ten filings, 2,610 indexed Children, eight Apple development
Cases, and eight NVIDIA held-out Cases. NVIDIA labels were frozen before the
formal run and were not used to tune fields, candidate counts, RRF weights,
rank constant, or gate thresholds.

## Retrieval protocol

| Lane | Configuration |
|---|---|
| BM25 | SmartCN; `contextualized_content^2` + `content`; Top 30 |
| Dense | Qwen3-Embedding-0.6B dynamic-QInt8 CPU; 1,024 dimensions; Top 30; HNSW candidates 100 |
| RRF | Application layer; `k=60`; equal BM25/Dense weights; deterministic Child-ID tie break |
| Filter | Hard company filter shared by both source lanes |

Every RRF result stores its source rank, source score, weight, and contribution.
The committed validator recomputes per-Case metrics and RRF contributions from the
canonical ranked lists.

## Aggregate result

### Development

| Strategy | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 0.562500 | 0.750000 | 0.543750 | 0.583822 | 0.000000 | 2 |
| Dense | 0.625000 | 0.750000 | 0.468750 | 0.514047 | 0.125000 | 2 |
| RRF | 0.625000 | 0.875000 | 0.422078 | 0.496731 | 0.125000 | 0 |

### Held-out

| Strategy | Recall@5 | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 0.687500 | 0.750000 | 0.458333 | 0.470754 | 0.375000 | 2 |
| Dense | 0.750000 | 0.875000 | 0.437829 | 0.548260 | 0.375000 | 0 |
| **RRF** | **0.750000** | **0.875000** | **0.703125** | **0.695469** | **0.250000** | **1** |

RRF matches the better single lane on held-out Recall@10 while improving MRR,
NDCG@10, and Hard Negative outrank rate in this frozen observation.

## Gate and decision

The pre-registered gate requires:

- held-out Recall@10 at least `0.75`;
- held-out Zero-Hit count at most `2`;
- held-out Hard Negative outrank rate at most `0.50`;
- held-out Chinese Recall@10 at least `0.50`;
- RRF Recall@10 not below the better single lane.

Measured result:

```text
gate_passed = true
rrf_held_out_chinese_recall_at_10 = 0.50
recommended_strategy = rrf
decision = RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE
```

This decision authorizes a later reranker experiment. It does not approve a
production retriever or answer path.

## Failure analysis

Important retained failures include:

- `nvda_q3_to_annual_authorization_progression`: RRF has no relevant Evidence in
  Top 10 and a Hard Negative appears at rank 13;
- `nvda_q2_to_q3_authorization_progression`: RRF finds the positive at rank 2,
  but the Hard Negative remains rank 1;
- `nvda_2025_q3_repurchase_state`: RRF first relevant rank is 8;
- held-out Chinese Recall@10 is only `0.50`, exactly at the gate boundary.

These failures are not removed or relabelled. They motivate reranking, stronger
temporal/version features, and a later third-company adversarial split.

## Runtime observation

For all 16 frozen queries:

```text
Query embedding: 2.023303 seconds total
BM25 wall time:  1.565026 seconds total
Dense wall time: 0.847358 seconds total
RRF fusion:      0.044692 seconds total
Maximum query:   67 tokens
Truncations:     0
```

These are one local bounded experiment observation, not online concurrency,
tail-latency, GPU, or SLA measurements.

## API and UI

- `GET /api/v1/evaluations/retrieval/hybrid/foundation`
  - validates M7/M8/M9/M10 identities;
  - recomputes metrics and RRF;
  - verifies the live Mapping, count, plugin, physical index, and Alias.
- `GET /api/v1/retrieval/debug/cases/{case_id}`
  - replays one frozen real-index Case;
  - exposes BM25, Dense, and RRF ranked lists plus contribution provenance.

The Research Workbench renders the three strategy metrics, protocol parameters,
selectable QueryBundles, ranked result lanes, source pages, excerpts, timing, and
capability boundaries.

## Explicit boundary

```text
real_index_retrieval_evaluated = true
hybrid_retrieval_evaluated = true
rrf_evaluated = true
debug_replay_available = true

live_query_api_available = false
product_retrieval_available = false
answer_path_enabled = false
reranker_evaluated = false
production_approved = false
retrieval_quality_claimable = false
```

The held-out split contains one NVIDIA company/event chain. A third isolated
company and untouched final-test split are still required before any unbiased or
production retrieval-quality claim.
