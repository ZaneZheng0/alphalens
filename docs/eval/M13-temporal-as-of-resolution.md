# M13 Temporal / As-Of Resolution

- Status: Completed deterministic foundation acceptance
- Executed on: 2026-08-03
- Resolver Config: `configs/temporal/temporal-as-of-resolution-v1.json`
- Dataset: `data/eval/gold/temporal-as-of-resolution-foundation-v1.json`
- Report: `data/eval/runs/temporal-as-of-resolution-foundation-v1.json`

## Purpose

M13 turns the M12 publication-date boundary into an auditable event-chain
resolver before embedding and Elasticsearch:

```text
controlled temporal query
→ explicit As-Of / publishedTo / reference-date cutoff
→ one AAPL or NVDA share-repurchase event chain
→ available versus future Filing partition
→ current and optional prior observation
→ evidence-backed adjacent PROGRESSES path
→ one- or two-document hard retrieval scope
→ existing BM25 / Dense / RRF / ContextPack
```

The resolver does not treat `PROGRESSES` as legal or field-level
supersession. It does not infer corrections, cancellations, conflicts, or a
winner between inconsistent values.

## Frozen identities

| Artifact | Identity |
|---|---|
| M7 Corpus | `2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4` |
| M7 Batch Report | `bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f` |
| M12 Controlled Retrieval Config | `3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4` |
| M13 Temporal Config | `270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a` |
| M13 Dataset | `a5987e8095edcd07fba28c3f68aac1d6db5ed80e5891d0b23a3a1064f1df88ef` |
| M13 Report | `92031f4fd0b3ebbd0cc8f6a8a2701475bb387394fbf457e402e04cb29a64bce1` |
| M13 Run ID | `9918f2694c18ac36e48244f95d4050403b955811ba6bfa1f41c755145473b7f6` |

The validator also reads every local immutable ChunkSet and verifies that each
applied relation Evidence Block resolves to a source page and at least one
covering Child.

## Acceptance Dataset

The 14 deterministic Cases cover:

- 9 Apple development Cases;
- 5 NVIDIA company-held-out Cases;
- 12 resolved cutoffs;
- 2 cutoffs before the first available Filing;
- `STATE_AS_OF`, `PROGRESSION_COMPARE`, and `LATEST_STATE`;
- explicit As-Of, explicit `publishedTo`, and deterministic reference-date
  fallback;
- first Filing, intermediate quarters, annual state, latest state, and
  document-type filtering;
- English and Chinese routing;
- current/prior selection, complete adjacent relation paths, and future
  exclusion.

This is a contract acceptance set over a fixed two-company corpus. It is not a
statistical benchmark, third-company adversarial split, or untouched final
test.

## Deterministic result

| Metric | Result |
|---|---:|
| Passed Cases | `14 / 14` |
| Current document accuracy | `1.000000` |
| Prior document accuracy | `1.000000` |
| Eligible scope accuracy | `1.000000` |
| Retrieval scope accuracy | `1.000000` |
| Future scope accuracy | `1.000000` |
| Progression path accuracy | `1.000000` |
| Relation Evidence accuracy | `1.000000` |
| Relation Evidence coverage | `1.000000` |
| Future leakage rate | `0.000000` |
| No-document handling accuracy | `1.000000` |

These values mean the implementation matches the committed expected outputs for
this fixed corpus. They do not establish generalized temporal reasoning
quality.

## Runtime behavior

- `STATE_AS_OF` and `LATEST_STATE` send only the current Filing to retrieval.
- `PROGRESSION_COMPARE` sends the current and prior eligible Filings.
- The timeline still exposes historical, filtered-out, and future nodes.
- The audit path contains every adjacent `PROGRESSES` edge up to the current
  observation, not only the final current/prior edge.
- A cutoff before the first Filing returns clarification before query
  embedding, BM25, or Dense search.
- Every applied edge exposes relation ID, source/target documents, effective
  date, Evidence Block, PDF page, covering Child IDs, and rationale.

## Local Compose acceptance

Executed on 2026-08-03 against the rebuilt six-service stack. Timings are
individual local observations, not benchmark, concurrency, p95/p99, or SLA
claims.

| Case | Status | Mode | Hard scope | Future excluded | Applied path | Observed total |
|---|---|---|---:|---:|---:|---:|
| Apple compare As-Of `2025-05-02` | `ONLINE_RETRIEVAL_COMPLETED` | `PROGRESSION_COMPARE` | 2 | 2 | 3 edges | 14,752.792 ms |
| NVIDIA compare As-Of `2024-08-28` | `ONLINE_RETRIEVAL_COMPLETED` | `PROGRESSION_COMPARE` | 2 | 2 | 1 edge | 2,210.505 ms |
| Apple state As-Of `2025-05-02` | `ONLINE_RETRIEVAL_COMPLETED` | `STATE_AS_OF` | 1 | 2 | 3 audit edges | 1,555.381 ms |
| Apple before first Filing | `CLARIFICATION_REQUIRED` | n/a | 0 | n/a | 0 | 1,258.493 ms |

The first Apple request includes one-time Qwen Runtime loading. The no-document
request reports zero embedding, BM25, Dense, RRF, and Context Compiler time.

Browser acceptance:

- 1280px: six-node Apple timeline, current/prior, two future nodes, three
  relation Evidence cards, and three retrieval lanes rendered with no
  page-level horizontal overflow.
- 390px viewport: document width `375px`, Temporal Inspector width `337.6px`,
  and no page-level horizontal overflow.
- NVIDIA As-Of rendered Q2 current, Q1 prior, two future nodes, and one verified
  relation Evidence card.
- Cutoff before the first Filing removed Temporal Inspector, ranked lanes, and
  ContextPack.
- Browser console warnings/errors: none.

## Explicit capability boundary

```text
PROGRESSES resolution: enabled
future-leakage protection: enabled
relation Evidence validation: enabled

CORRECTS / SUPERSEDES / CANCELS: unavailable
field-level conflict resolution: unavailable
answer generation: disabled
Agent tools: disabled
multimodal model: disabled
production approval: false
generalization claimable: false
```

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

The `--write` mode on the M13 validator is only for deliberate artifact
regeneration before freezing new identities. Normal verification is read-only.
