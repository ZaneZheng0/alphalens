# M13 Temporal / As-Of Resolution

- Status: Completed and verified on 2026-08-03

## Objective

Turn the M12 publication cutoff into an auditable event-chain resolver while
preserving every M7-M12 identity.

```text
temporal query
→ one supported company and event chain
→ explicit or reference-date As-Of cutoff
→ available / future document partition
→ latest eligible current document
→ optional prior document for progression questions
→ evidence-backed PROGRESSES path
→ hard retrieval document IDs
→ existing BM25 / Dense / RRF / ContextPack
```

## Scope

- AAPL and NVDA share-repurchase event chains only;
- one canonical `temporal-as-of-resolution-v1` Config;
- explicit As-Of, explicit publication cutoff, latest, and reference-date
  fallback;
- current-state and progression-comparison query modes;
- available, current, prior, historical, filtered-out, and future timeline
  roles;
- only M7 `PROGRESSES` relations;
- every applied relation must expose its source-owned Evidence Block, page, and
  covering Child IDs;
- current/prior document IDs become the Elasticsearch hard filter;
- Temporal Resolution is returned beside the existing ContextPack;
- desktop and mobile timeline inspection in the online workbench.

## Explicit boundaries

- `PROGRESSES` is not legal supersession and must not mark old documents
  `SUPERSEDED`;
- no `CORRECTS`, `SUPERSEDES`, `CANCELS`, `SUPPLEMENTS`, or
  `CorrectionItem` exists in the current corpus;
- no field-value reconciliation or conflict winner is inferred;
- dates have calendar-day granularity because the source Manifests do not
  contain intraday publication times;
- no answer generation, Agent tool, or multimodal model is enabled;
- no third-company adversarial or final-test claim is introduced.

## Failure states

| State | Behavior |
|---|---|
| No event for company/type | fail closed with an integrity error |
| No document available by cutoff | clarification before embedding/search |
| Missing adjacent `PROGRESSES` edge | HTTP `500` integrity failure |
| Relation effective after cutoff | excluded; cannot enter the applied path |
| Missing relation Evidence locator | HTTP `500` integrity failure |
| Upstream Corpus/Batch/M12 drift | HTTP `500` integrity failure |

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

Browser acceptance must inspect Apple and NVIDIA As-Of paths, current/prior
selection, excluded future filings, relation Evidence, clarification before the
first filing, and 1280 px / 390 px overflow.

## Deterministic acceptance freeze

- Dataset:
  `data/eval/gold/temporal-as-of-resolution-foundation-v1.json`
- Dataset fingerprint:
  `a5987e8095edcd07fba28c3f68aac1d6db5ed80e5891d0b23a3a1064f1df88ef`
- Report:
  `data/eval/runs/temporal-as-of-resolution-foundation-v1.json`
- Report fingerprint:
  `92031f4fd0b3ebbd0cc8f6a8a2701475bb387394fbf457e402e04cb29a64bce1`
- Run ID:
  `9918f2694c18ac36e48244f95d4050403b955811ba6bfa1f41c755145473b7f6`
- Cases: 14 total; 9 Apple development and 5 NVIDIA held-out.
- Result: all deterministic selection/path checks passed; future leakage rate
  `0.0`.

This is a fixed-corpus contract acceptance set, not a generalized temporal
reasoning benchmark or final-test claim.
