# M20 Selective Multimodal Evidence

- Status: Completed
- Started: 2026-08-05
- Completed: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Frozen upstream baseline: M19 commit `8b353c0`

## Objective

Accept AC-04 without replacing the verified text path or enabling an
unevaluated visual model:

~~~text
text-first trigger
→ one target PDF page
→ immutable page/chart/table Artifacts
→ at most one visual Provider call
→ exact chart-value-to-table-Cell validation
→ structured Evidence cards and PDF BBox
→ explicit text-preserving failure fallback
~~~

## Accepted source boundary

- Apple Inc. 2024 Form 10-K;
- PDF page 23 / zero-based page index 22;
- Company Stock Performance chart and its source table;
- September 2024 values:
  - Apple Inc. `430`;
  - S&P 500 Index `210`;
  - Dow Jones U.S. Technology Supersector Index `322`.

This is an acceptance fixture, not the M21 final multimodal test set.

## Architecture

- core contracts and deterministic trigger/validation policy in
  `alphalens_core.multimodal`;
- independent Worker renderer using PyMuPDF and bounded Clip regions;
- immutable local/MinIO `VisualAssetStore`;
- Provider-neutral Adapter with a deterministic offline acceptance Provider;
- bounded FastAPI query, Artifact content, and Eval foundation endpoints;
- React Evidence light table with chart image, structured table, text fallback,
  and PDF.js server-owned BBox;
- frozen M20 Dataset/Report and an end-to-end Validator.

## Failure and safety rules

1. text-only requests use zero visual calls;
2. unsupported prediction requests may spend the one call but return zero
   numbers;
3. unsupported period/series or missing Artifact fails closed;
4. values that do not match the authoritative same-page table Cell are
   rejected;
5. renderer version, source Hash, page, and BBox drift are rejected;
6. the frontend never parses untrusted server Markdown as executable HTML;
7. real VLM and answer-model execution remain disabled.

## Acceptance

1. source PDF and DocumentIR identities remain unchanged;
2. page/chart/table PNG bytes are deterministic and identical in local and
   MinIO storage;
3. chart and table content endpoints support immutable ETag, Cache-Control,
   and single byte Range responses;
4. chart query returns PDF 23, one Provider call, and 430/210/322 with exact
   row/column Cell matches;
5. table query uses the same authoritative table Artifact;
6. text-only query returns `TEXT_ONLY`, zero calls, and no visual numbers;
7. visual failure returns `FAILED`, preserves text/PDF and the historical
   source table, and leaves `inspection.numericValues` empty;
8. the frozen 12-Case Eval passes trigger, target-page, BBox, numeric,
   abstention, fallback, identity, and call-limit checks;
9. desktop/mobile browser states have no page-level overflow or console errors;
10. all frozen M7/M9-M19 Validators continue to pass.

## Verification

~~~powershell
uv run python scripts/build_m20_multimodal_foundation.py
uv run python scripts/build_m20_multimodal_eval.py
uv run python scripts/validate_m20_selective_multimodal.py

pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest

docker compose config --quiet
~~~

## Completion evidence

- ArtifactSet:
  `48fe8078126b03047eae92ebc29870c6266e00facc0003a706e9c27b38a988af`;
- config:
  `cc68d33dfb530b3a428938c317939b0b0fa9dcb90aad6fd93fe24978c06ac354`;
- renderer:
  `73cacd7d7344d469fa8dd3cfe8e0e602f8a0a187551855c48bf5282b5c290d0f`;
- Dataset/Report/Run:
  `6751bb33…dc7f0`, `e848dc89…49002f`, and
  `4100c91a…18e4`;
- 12/12 frozen Cases passed;
- 16 frontend files / 63 tests and 321 Python tests passed;
- all frozen M7/M9-M15/M17-M20 Validators passed;
- OpenAPI and generated TypeScript were byte-stable;
- chart, text-only, and visual-failure browser routes passed at desktop and
  390px widths with no console warnings/errors.

## Explicit non-claims

- no real VLM or answer LLM was evaluated or called;
- one Apple page does not prove general chart/table understanding;
- deterministic scanned/tampered variants are not additional real documents;
- 12/12 is bounded contract acceptance, not unbiased final-test quality;
- production approval remains false until M21-M23 are accepted.
