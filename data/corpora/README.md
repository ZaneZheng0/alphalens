# Temporal corpus artifacts

This directory contains small committed identities and audit reports. Source PDFs,
DocumentIR, and ChunkSet payloads remain ignored runtime data under `data/raw/` or
MinIO.

## M7 foundation

```text
temporal-repurchase-foundation-v1.json
  Canonical 10-document, two-company temporal corpus.

reports/temporal-repurchase-foundation-v1.batch.json
  Canonical idempotent acquisition / parse / chunk verification snapshot.
```

Frozen split:

```text
Apple:  6 filings → development
NVIDIA: 4 filings → held_out
```

The corpus records two filing-reported share-repurchase progress chains and eight
`PROGRESSES` edges. It does not claim `CORRECTS`, `SUPERSEDES`, or `CANCELS`.

Verified identities:

```text
Corpus fingerprint:
2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4

Batch report fingerprint:
bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f

ChunkConfig fingerprint:
6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e
```

Run the bounded batch with a safe corpus filename:

```powershell
uv run python -m alphalens_worker.corpus `
  --corpus temporal-repurchase-foundation-v1.json
```

The committed report was produced by an idempotent rerun where all ten source,
DocumentIR, and ChunkSet artifacts returned `ALREADY_PRESENT`.

Validate the committed relations and Eval labels against exact local artifacts:

```powershell
uv run python scripts/validate_m7_temporal_foundation.py
```

M7 explicitly reports:

```text
MODEL_SELECTION_NOT_RUN
ADVERSARIAL_SPLIT_DEFERRED
```

## M9 selected-Qwen index foundation

```text
reports/qwen-embedding-corpus-foundation-v1.json
  Compact identity for ten verified selected-Qwen vector artifacts.

reports/qwen-corpus-index-foundation-v1.json
  Canonical Elasticsearch publication result and capability boundary.
```

Published identity:

```text
Embedding Manifest:
82c1edabf78dd508bc977ee7629423214e4c51112e7acc626b89ffeb5478393b

Physical index:
alphalens_filings_v002_ca866c030b4e

Alias:
alphalens_filings_foundation_current

Indexed Children:
2610
```

The large Qwen Runtime and vector arrays remain ignored under `data/raw/`. M9 does
not enable a product query endpoint, Hybrid Retrieval, RRF, reranking, answer
generation, or production approval.
