# M10 Plan: Hybrid Retrieval Foundation

- Status: In progress
- Date: 2026-08-03
- Branch: `feature/m10-hybrid-retrieval-foundation`
- Base branch: `feature/m9-qwen-index-foundation`
- Related PRD sections: 11.3, 11.9, 30, 46.2, 47

## Objective

Measure the first real query path against the immutable M9 Elasticsearch Alias:

```text
frozen M7 temporal Dataset
→ deterministic QueryBundle and Metadata Filter
→ Elasticsearch SmartCN BM25 Top 30
→ pinned Qwen QInt8 query embedding
→ Elasticsearch HNSW Dense Top 30
→ application-layer weighted RRF
→ stable-evidence metrics and failure analysis
→ validated read-only Retrieval Debug replay
```

M10 evaluates retrieval only. The fixed ResearchAnswer remains a deterministic
Fixture and must not silently start using M10 results.

## Frozen inputs

M10 must fail closed unless all of these identities remain unchanged:

- M7 temporal Corpus, Batch Report, Dataset, DocumentIR, and ChunkSets;
- M8 selection Config, Report, selected Qwen candidate, runtime, and query format;
- M9 foundation EmbeddingConfig, IndexConfig, Index Report, physical index, and
  `alphalens_filings_foundation_current` Alias;
- complete 2,610-Child corpus identity.

Held-out NVIDIA labels must not be used to tune query text, fields, weights,
candidate counts, rank constants, or acceptance thresholds.

## QueryBundle and filter boundary

The deterministic QueryBundle records:

- Case ID and raw question;
- whitespace-normalized question;
- language and query type;
- uppercase company filters;
- optional document, document-type, and publication-date filters;
- route `hybrid_retrieval_foundation`;
- exact retrieval configuration fingerprint.

M10 performs no LLM query rewriting, translation, entity extraction, temporal
reasoning, or hidden Gold-label filtering.

## Retrieval protocol

### BM25

- Elasticsearch SmartCN;
- `contextualized_content^2` plus `content`;
- Top 30;
- deterministic application-side tie breaking by Child ID.

### Dense

- selected `Qwen/Qwen3-Embedding-0.6B`;
- exact M8 dynamic-QInt8 ONNX CPU Runtime;
- committed finance retrieval instruction;
- normalized 1,024-dimensional query vector;
- HNSW Top 30 with `num_candidates=100`;
- the same hard Metadata Filter as BM25.

### RRF

- application-layer fusion;
- `rank_constant=60`;
- equal committed BM25 and Dense weights;
- Top 30 output;
- every fused result records source ranks, source scores, and contribution terms.

No Cross-Encoder reranker is added in M10.

## Evaluation and decision

The canonical report stores:

- complete M7/M8/M9/config identities;
- all 16 QueryBundles;
- BM25, Dense, and RRF ranked outputs;
- per-Case stable-evidence metrics and failure codes;
- full, development, held-out, language, query-type, and tag slices;
- measured query-embedding, BM25, Dense, and fusion durations;
- pre-registered gate result and recommended foundation strategy;
- explicit non-production limitations.

The gate requires:

- held-out Recall@10 at least 0.75;
- at most two held-out zero-hit cases;
- held-out Hard Negative outrank rate at most 0.50;
- held-out Chinese Recall@10 at least 0.50;
- RRF Recall@10 not below the better single retrieval lane.

Failure is a valid measured outcome. M10 must not retune against held-out labels.

## API and frontend

Add:

- `GET /api/v1/evaluations/retrieval/hybrid/foundation`;
- `GET /api/v1/retrieval/debug/cases/{case_id}`.

The API validates the canonical report, recomputes label metrics and RRF
contributions, cross-checks M7/M8/M9 identities, and verifies the live M9 Alias.
Debug responses replay the frozen real-index run; they do not execute arbitrary
queries or load the model in the API process.

The frontend adds a Retrieval Observatory showing:

- BM25 / Dense / RRF held-out metrics;
- exact Top-K, HNSW, and RRF parameters;
- selectable frozen Cases and QueryBundle filters;
- three ranked lanes and RRF contribution provenance;
- failure, loading, empty, and unavailable states;
- explicit `live_query_executed=false`, `answer_path_enabled=false`, and
  `reranker_evaluated=false` disclosures.

## Failure paths

Tests must cover:

- invalid or drifting retrieval Config;
- stale M7/M8/M9 identity;
- unavailable or wrong Elasticsearch Alias;
- malformed/duplicate/cross-filter search hits;
- wrong query-vector dimensions or normalization;
- RRF formula, tie-breaking, and contribution drift;
- report Case, metric, split, or run-ID drift;
- unknown Debug Case;
- frontend loading, error, empty, selection, and verified states.

Default tests use synthetic ChunkSets, vectors, and a fake search backend. The
formal report requires the real M9 index and pinned local Qwen Runtime.

## Definition of done

- committed retrieval Config is frozen before the formal held-out run;
- real BM25 and Dense searches execute against the M9 Alias;
- application-layer RRF is deterministic and auditable;
- all three strategies are evaluated on the frozen temporal Dataset;
- canonical report and validation script are committed;
- read-only summary and Case Debug APIs fail closed on drift;
- the Retrieval Observatory renders the measured result honestly;
- frontend, Python, contract, Compose, live API, and browser checks pass;
- README, STATUS, ADR, configuration docs, and Eval docs are updated.

