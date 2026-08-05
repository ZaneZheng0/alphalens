# M19 Correction-Aware Temporal RAG

- Status: Completed local acceptance
- Executed on: 2026-08-05
- Corpus: `transunion_correction_foundation_v1`
- Corpus fingerprint: `8bead05da6eeb07024ba4a87f8498fef860745611b0281c12828fcca7dfa0d2e`
- Config: `correction-aware-temporal-v1`
- Config fingerprint: `6588055ac920fc072a9075be1ef6ee3230d768c5ec1bf77a0bab3611b8bbb153`
- Dataset fingerprint: `e670a2861ec98aa265e8703eb7b332f3c8e55b7fde6d64f1b65b3935c9bb3ced`
- Report fingerprint: `3e0dc5a231da293a184aee32a751c14e8d0bb4b00d0692d5fe1f147d639ad99f`
- Run ID: `fb6546d2e1308912498a18537925dcceb90242e623c0bd9b26e2cf1ce076ba8d`

## Purpose

M19 proves AC-02 on a real, source-verifiable correction chain without changing
the frozen M7/M13 availability model:

```text
TransUnion Q3 2023 Form 10-Q
→ field-level CORRECTS
TransUnion Q3 2023 Form 10-Q/A Amendment No. 1
→ field-level SUPPLEMENTS
TransUnion Q3 2024 Form 10-Q confirmation
→ deterministic As-Of effective value
→ old / corrected / adopted Evidence
→ synchronized original / correction PDF comparison
```

The accepted primary field is Q3 2023 goodwill impairment:
`$495.0 million → $414.0 million`, adjustment `-$81.0 million`.
The original document becomes `PARTIALLY_CORRECTED`; it is not treated as a
whole-document replacement, and unchanged Q3 2023 revenue `$968.7 million`
remains citable from the original filing.

## Real-source artifact acceptance

| Document | Bytes | Pages | Parents | Children | SHA-256 |
|---|---:|---:|---:|---:|---|
| Q3 2023 10-Q original | 677,703 | 55 | 92 | 179 | `bb3e2924…e050ed596` |
| Q3 2023 10-Q/A correction | 713,901 | 59 | 99 | 191 | `35358846…eb7f1fad` |
| Q3 2024 10-Q supplement | 804,647 | 58 | 95 | 176 | `d60fed9e…d5648e69` |

The M19 validator rechecked all three Manifest identities, PDF magic/size/Hash,
DocumentIR and ChunkSet Hashes, eight Evidence Blocks, quote containment,
normalized BBoxes, Child coverage, old/new/adjustment values, and the unchanged
revenue value. Each document content endpoint returned a valid byte-range
response with HTTP `206`.

## Deterministic resolution acceptance

| Probe | Accepted result |
|---|---|
| Before 2023-10-24 | `NO_DOCUMENT`; no value fabricated |
| As-Of 2023-12-31 | Original goodwill impairment `$495.0m`; future amendment excluded |
| As-Of 2024-02-01 | Adopted `$414.0m`; old `$495.0m`; adjustment `-$81.0m` |
| Original status after amendment | `PARTIALLY_CORRECTED` |
| Amendment status | `CORRECTION` |
| Unchanged revenue | `$968.7m` remains citable from original Evidence |
| As-Of 2024-10-25 | Supplement available; adopted value remains `$414.0m`; one confirmation Evidence |
| Equal-precedence incompatible fixture | `CONFLICTED`; two candidates; no adopted value |
| Missing As-Of | `NEEDS_CLARIFICATION` |
| Unsupported company | HTTP `422`; bounded scope fails closed |

The service resolves documents before Evidence retrieval, never selects by
array order, and does not silently convert `FIELD_LEVEL` relations into
`DOCUMENT_LEVEL` supersession.

## Frozen Eval

The committed Dataset contains 12 Cases: six development, four held-out, and
two adversarial policy fixtures. All 12 passed.

| Metric | Result |
|---|---:|
| Effective-value accuracy | 1.0 |
| Old-value accuracy | 1.0 |
| Adjustment accuracy | 1.0 |
| Available/future scope accuracy | 1.0 / 1.0 |
| Evidence accuracy | 1.0 |
| Relation type/scope accuracy | 1.0 / 1.0 |
| Version-status accuracy | 1.0 |
| Conflict detection accuracy | 1.0 |
| Unchanged-field preservation accuracy | 1.0 |
| No-silent-merge accuracy | 1.0 |
| Future leakage rate | 0.0 |

The document-level supersession and equal-precedence conflict Cases are
deterministic policy fixtures. They prove resolver behavior; they are not
additional real TransUnion source chains.

## API and frontend acceptance

- `POST /api/v1/temporal/corrections/query` returns normalized routing,
  available documents, relations, statuses, old/new/adopted values, conflicts,
  unchanged fields, and server-owned Evidence locators;
- `GET /api/v1/evaluations/corrections/foundation` exposes the cross-validated
  frozen Dataset/report state;
- `/corrections` restores question, As-Of, and audited field from the URL;
- the timeline distinguishes available and future documents plus
  `PARTIALLY_CORRECTED`, `CORRECTION`, and `APPLICABLE` states;
- the field redline shows `$495.0m → $414.0m → $414.0m` and the `-$81.0m`
  adjustment without browser-side calculation;
- the original-only view explicitly shows `not available at cutoff` for the
  not-yet-published correction;
- the revenue view shows `$968.7m` and `outside explicit correction scope`;
- the later-confirmation view exposes `SUPPLEMENT PDF 33` and one confirmation
  Evidence;
- the dual PDF.js viewer uses shared zoom and synchronized page offset while
  retaining independent server-owned BBoxes and internal mobile scroll.

At `1280 x 900`, root/body client and scroll widths were all `1265`. At
`390 x 844`, they were all `375`. The corrected, original-only, unchanged
revenue, and later-confirmation routes were rechecked after a full Compose
rebuild. Browser warning/error logs were empty.

## AC-02 acceptance

AC-02 is accepted for the bounded M19 slice:

1. the timeline contains the real original, amendment, and later confirmation;
2. field-level correction is explicitly distinct from document-level
   supersession;
3. old/new/adopted values and reasons are visible and source-backed;
4. unchanged original Evidence remains usable;
5. conflicting applicable values produce `CONFLICTED` and no answer;
6. future documents are excluded by As-Of;
7. the original and amendment PDFs open at the validated pages and regions.

## Repository verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest

uv run python scripts/build_m19_correction_corpus.py
uv run python scripts/build_m19_correction_eval.py
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m9_index_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py
uv run python scripts/validate_m17_durable_execution.py
uv run python scripts/validate_m18_research_controls_sql_chart.py
uv run python scripts/validate_m19_correction_temporal_rag.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

The accepted suite contained 57 frontend tests and 299 Python tests. ESLint,
TypeScript, Vite, Ruff, Pyright, all listed Validators, OpenAPI regeneration,
and the full Compose rebuild passed. OpenAPI JSON and generated TypeScript
declarations were byte-stable across two consecutive generations.

## Explicit non-claims

- this is one real company, one report period, three filings, and five audited
  fields; it does not satisfy the M21 final data scale;
- `CorrectionItem` values are manually reviewed core-field annotations, not an
  automatic arbitrary-table correction extractor;
- `deterministic-offline-template-v1` remains the answer provider, and the M19
  correction endpoint does not call an answer LLM;
- synthetic conflict/supersession fixtures do not add real-source coverage;
- 12/12 on the bounded frozen Dataset is not a production-quality or unbiased
  final-test claim;
- selective multimodal Evidence, final scale, security/performance approval,
  and document operations remain M20-M23.
