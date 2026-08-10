# M20 Selective Multimodal Evidence

- Status: Completed local acceptance
- Executed on: 2026-08-05
- Config: `selective-multimodal-evidence-v1`
- Config fingerprint:
  `cc68d33dfb530b3a428938c317939b0b0fa9dcb90aad6fd93fe24978c06ac354`
- Renderer fingerprint:
  `73cacd7d7344d469fa8dd3cfe8e0e602f8a0a187551855c48bf5282b5c290d0f`
- ArtifactSet fingerprint:
  `48fe8078126b03047eae92ebc29870c6266e00facc0003a706e9c27b38a988af`
- Dataset fingerprint:
  `6751bb33a5fe56de76d2cf98ec92ce4682bb58e1533cd977e1418e68d77dc7f0`
- Report fingerprint:
  `e848dc89d013adb73bc32a384c76e20698144b500bd1d434a7dfb7a53d49002f`
- Run ID:
  `4100c91a1186a61089cb15ba8efda65f99aaae9871e4767e44f529b2b00818e4`

## Purpose

M20 proves that AlphaLens can add visual Evidence selectively while retaining
the accepted text, Citation, Numeric, Temporal, and immutable-source
boundaries. The accepted success route is:

~~~text
explicit chart question
→ text-first target selection
→ Apple 2024 10-K PDF 23
→ one chart Artifact
→ one deterministic acceptance Provider call
→ 430 / 210 / 322
→ exact same-page source-table Cell matches
→ chart, table, text, and PDF Evidence
~~~

## Artifact acceptance

| Artifact | Bytes | Dimensions | SHA-256 |
|---|---:|---:|---|
| Page image | 125,430 | 1224 × 1584 | `30e51b8b…0ab5a` |
| Chart | 53,360 | 1025 × 690 | `1736dfef…ae2` |
| Table | 18,185 | 1025 × 150 | `25ae8c4e…2cd0` |

The M20 Validator verified source and DocumentIR Hashes, page identity,
renderer fingerprint, Artifact IDs, PNG magic/dimensions/Hash, chart/table
BBoxes, immutable object keys, and byte equality between local storage and
MinIO. Rebuilding returned `created=false` for all three existing objects.

## Numeric and Evidence acceptance

| Series | Period | Value | Accepted Cell |
|---|---|---:|---|
| Apple Inc. | September 2024 | 430 | row 1, column 6 |
| S&P 500 Index | September 2024 | 210 | row 2, column 6 |
| Dow Jones U.S. Technology Supersector Index | September 2024 | 322 | row 3, column 6 |

The result also preserves two server-owned text Evidence Blocks and exposes:

- target PDF page 23 / page index 22;
- chart BBox
  `0.080882, 0.157828, 0.918301, 0.593434`;
- table BBox
  `0.080882, 0.606061, 0.918301, 0.700758`;
- immutable chart/table content URLs;
- exact Artifact, row, column, period, series, and value identities.

## Frozen Eval

The Dataset contains 12 Cases: four development, four held-out, and four
adversarial.

Coverage includes:

- explicit chart intent;
- incomplete table structure;
- table Evidence;
- text-only zero-call routing;
- visual prediction refusal;
- scanned/low-text/insufficient-text triggers;
- Chinese target-page intent;
- BBox identity;
- wrong period and wrong series;
- tampered numeric rejection.

| Metric | Result |
|---|---:|
| Passed Cases | 12 / 12 |
| Trigger precision | 1.0 |
| Trigger recall | 1.0 |
| Target-page accuracy | 1.0 |
| Visual-BBox accuracy | 1.0 |
| Numeric accuracy | 1.0 |
| Status accuracy | 1.0 |
| Failure-abstention accuracy | 1.0 |
| Text-fallback accuracy | 1.0 |
| Artifact-identity accuracy | 1.0 |
| Max-visual-call compliance | 1.0 |

These metrics apply only to the frozen bounded acceptance Dataset.

## API and frontend acceptance

- `POST /api/v1/multimodal/query` supports chart, table, text-only, and
  explicit visual-failure paths;
- `GET /api/v1/multimodal/artifacts/{artifact_id}/content` validates Artifact
  identity and supports ETag, immutable Cache-Control, and a single Range;
- `GET /api/v1/evaluations/multimodal/foundation` recomputes and
  cross-validates the frozen identities and metrics;
- `/multimodal` restores question, period, series, and failure intent from
  URL state;
- the trigger rail explains why the visual path was or was not activated;
- the chart Evidence card, structured React table, numeric ledger, text
  fallback, and PDF.js BBox are all server-owned;
- text-only returns `0/0` calls;
- visual failure leaves `inspection.numericValues` empty and retains
  text/PDF plus the clearly labelled historical source table;
- React never executes the server Markdown projection.

Desktop and 390 × 844 browser acceptance showed no page-level horizontal
overflow. Chart success, text-only, and visual-failure routes were exercised;
browser warning/error logs were empty.

## AC-04 acceptance

AC-04 is accepted for this bounded slice:

1. a chart-dependent question routes to the correct page and region;
2. the chart image, title, legend/series, nearby text, and source entry are
   visible;
3. each displayed number is cross-validated against an authoritative table
   Cell;
4. the PDF opens at the server-owned page and chart BBox;
5. text-only requests avoid visual work;
6. unsupported visual prediction fails explicitly without predicted or
   validated answer values; historical source-table Evidence remains labelled
   as context.

## Repository verification

~~~powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest

uv run python scripts/build_m20_multimodal_foundation.py
uv run python scripts/build_m20_multimodal_eval.py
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
uv run python scripts/validate_m20_selective_multimodal.py

docker compose config --quiet
~~~

The accepted suite contained 63 frontend tests and 321 Python tests. ESLint,
TypeScript, Vite, Ruff, Pyright, all listed Validators, OpenAPI regeneration,
and Compose configuration passed. OpenAPI JSON and generated TypeScript
declarations were byte-stable across consecutive generations.

## Explicit non-claims

- the accepted source is one Apple page, not a final multimodal corpus;
- the chart/table coordinates and Cells are reviewed acceptance annotations,
  not a claim of arbitrary automatic table extraction;
- scanned and tampered Cases are deterministic adversarial variants;
- `real_vlm_enabled=false`, `model_called=false`, and the answer model is
  not enabled;
- 12/12 does not establish unbiased final-test or production quality;
- final corpus scale, unified security/performance approval, and product
  operations remain M21-M23.
