# M7 Temporal Held-out Dataset Foundation

- Frozen on: 2026-08-03
- Corpus:
  `data/corpora/temporal-repurchase-foundation-v1.json`
- Batch report:
  `data/corpora/reports/temporal-repurchase-foundation-v1.batch.json`
- Dataset:
  `data/eval/gold/temporal-repurchase-heldout-foundation-v1.json`
- Purpose: freeze a leakage-safe multi-document evaluation boundary before model
  selection

## Identities

```text
Corpus fingerprint:
2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4

Batch report fingerprint:
bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f

ChunkConfig fingerprint:
6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e

Dataset fingerprint:
3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d
```

## Frozen corpus

```text
Companies:           2
Official PDFs:       10
Apple documents:      6 development
NVIDIA documents:     4 held_out
Corporate events:     2 share-repurchase chains
Document relations:   8 PROGRESSES
```

Each source is a direct official PDF with a committed byte size, MIME type, allowed
Host, and SHA-256. Source bytes, DocumentIR, and ChunkSet payloads remain outside Git
under the ignored local object store or MinIO.

The committed Batch Report records an idempotent rerun:

```text
10 source artifacts:    ALREADY_PRESENT
10 DocumentIR artifacts: ALREADY_PRESENT
10 ChunkSet artifacts:   ALREADY_PRESENT
```

All documents use the exact `pymupdf-v1` parser contract and
`parent-child-filings-v2`, which adds explicit 10-K/10-Q support without mutating the
historical M4–M6 ChunkConfig.

## Dataset

```text
Source documents:       10
Cases:                  16
Required Evidence:      21
Hard Negatives:         16
Development cases:       8 Apple
Held-out cases:           8 NVIDIA
English / Chinese:       12 / 4
Stable labels:           true
Selection eligible:      false
```

Every Evidence and Hard Negative label binds to:

```text
document_id
stable DocumentIR block_id
page_index / page_number
exact character range
exact source span
```

The labels never bind directly to configuration-dependent Chunk IDs. Validation
requires exact source text and current Child coverage, and rejects a Hard Negative
that shares a covering Child with the Evidence it is intended to challenge.

## Split policy

The committed policy is:

```text
company_event_chain_isolated_v1
```

Rules:

- one company cannot cross `development` and `held_out`;
- one event chain cannot cross splits;
- related source and target documents cannot cross splits;
- held-out NVIDIA labels cannot tune prompts, ChunkConfig, retrieval weights,
  thresholds, or candidate-selection policy;
- an adversarial split remains deferred until a third isolated company or event
  chain exists.

This preserves a real company-held-out boundary instead of manufacturing three
partitions from two companies.

## Relation semantics

M7 uses only `PROGRESSES`. A source filing may progress a target filing when:

- both documents belong to the same company and event;
- both documents are in the same split;
- source and target differ;
- the source publication date is strictly later;
- the source DocumentIR contains the declared Evidence Block.

The relation means that the later filing reports a later state of the same
share-repurchase program. It does not claim field-level correction, legal
supersession, or cancellation.

## Revalidation

After all ten canonical local artifacts exist:

```powershell
uv run python scripts/validate_m7_temporal_foundation.py
```

The command reads committed identities and exact content-addressed DocumentIR and
ChunkSet files. It does not download data, mutate artifacts, run a model, or produce
retrieval metrics.

## What this foundation proves

- immutable multi-document source identity is reproducible;
- batch acquisition, parsing, and filing chunking are deterministic and idempotent;
- event chronology and relation Evidence are machine validated;
- company and event-chain split leakage fails closed;
- stable Evidence labels survive a multi-document, multi-company corpus;
- the API and frontend can expose a held-out corpus without implying model quality.

## What it does not prove

- BGE-M3 or Qwen3-Embedding quality;
- Recall, MRR, NDCG, latency, or cost on the M7 Dataset;
- production Dense, Hybrid, RRF, or reranker behavior;
- Temporal RAG, As-Of retrieval, correction handling, or answer quality;
- adversarial generalization;
- a production embedding-model selection.

The public capability boundary remains:

```text
MODEL_SELECTION_NOT_RUN
ADVERSARIAL_SPLIT_DEFERRED
production_candidate_selection_eligible = false
temporal_rag_available = false
product_retrieval_available = false
```
