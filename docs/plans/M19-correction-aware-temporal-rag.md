# M19 Correction-Aware Temporal RAG

- Status: Completed
- Started: 2026-08-05
- Completed: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Frozen upstream baseline: M18 commit `aebc4a4`

## Objective

Add one real, source-verifiable correction chain without mutating the frozen M7
or M13 corpus identities:

```text
TransUnion Q3 2023 original Form 10-Q
→ Amendment No. 1 Form 10-Q/A
→ later Form 10-Q confirmation/supplement
→ As-Of availability and version status
→ field-level CorrectionItem resolution
→ explicit old/new/adopted value and rationale
→ synchronized original/correction PDF comparison
```

The primary accepted correction is the Q3 2023 goodwill-impairment restatement:
`$495.0 million → $414.0 million`, an adjustment of `-$81.0 million`. The
amendment explicitly says only specified information is amended/restated and
other information remains unmodified. Therefore the original is
`PARTIALLY_CORRECTED`, not silently treated as wholly superseded.

## Source boundary

Use only immutable official TransUnion Investor Relations PDFs:

- original Q3 2023 Form 10-Q, filed 2023-10-24;
- Amendment No. 1 Form 10-Q/A, filed 2024-01-22;
- Q3 2024 Form 10-Q, filed 2024-10-24, confirming corrected comparative values.

Each source receives a strict Manifest, expected byte size and SHA-256, controlled
acquisition, exact PyMuPDF DocumentIR, and a new immutable
`parent-child-corrections-v1` ChunkSet. Source PDFs remain outside Git.

## Compatibility rule

- do not change `temporal_repurchase_foundation_v1`, its fingerprint, or the
  M13 `temporal-as-of-resolution-v1` result;
- do not add correction edges to the M7 model, whose validator intentionally
  accepts only `PROGRESSES`;
- add a separate correction corpus/config/resolver and dedicated API surface;
- keep M18 Agent, SQL, Answer, Citation, and Task identities unchanged;
- no correction value, page, Block, quote, relation, or status may be inferred
  by the browser or answer provider.

## Domain contracts

- `VersionStatus`:
  `APPLICABLE | PARTIALLY_CORRECTED | SUPERSEDED | CORRECTION | CONFLICTED | UNKNOWN`;
- relations:
  `CORRECTS | SUPERSEDES | SUPPLEMENTS | CANCELS | REFERENCES`;
- relation scope:
  `FIELD_LEVEL | DOCUMENT_LEVEL`;
- `CorrectionItem` binds relation, field path, report period, unit, old/new
  normalized values, effective time, old/new Evidence locators, and rationale;
- effective-value resolution is deterministic by As-Of time and relation
  precedence;
- two equally applicable incompatible values produce `CONFLICTED`; the service
  never silently merges or selects by array order;
- fields not listed in a field-level correction remain citable from the original
  document.

## API and retrieval

Add a bounded correction query endpoint for TransUnion and the frozen accepted
fields. It must:

1. normalize company, As-Of, report period, and field aliases;
2. stop before the first available document;
3. determine available immutable documents before Evidence retrieval;
4. resolve version statuses and effective values;
5. retrieve exact stable-Evidence Blocks/Chunks from only the available scope;
6. return old/new/adopted values, reasons, relations, conflicts, and unchanged
   original Evidence;
7. return server-owned PDF content URLs, pages, Blocks, quotes, and normalized
   BBoxes for the comparison viewer.

The endpoint is a bounded deterministic correction slice, not a general
financial-statement or generative-answer API.

## Frontend

- dedicated Correction-Aware Temporal workbench and example questions;
- As-Of control and resolved field display;
- timeline nodes with availability and version status;
- relation scope, old/new/adopted value, adjustment, source, and rationale;
- explicit `FIELD_LEVEL ≠ DOCUMENT_LEVEL` and no-silent-merge disclosure;
- unchanged-field Evidence proving original content remains usable;
- synchronized original/correction PDF viewers with shared zoom, page reset,
  independently server-owned BBoxes, and mobile internal scroll;
- conflict/unknown/no-document/load/render failures do not fabricate an answer.

## Eval

Freeze a correction Dataset and deterministic report covering at least:

- before-original no-document;
- original-only old value;
- correction available and adopted;
- supplement available and confirmation visible;
- unchanged original field remains citable;
- document-level supersession policy fixture;
- duplicate identical correction idempotency;
- incompatible simultaneous corrections produce conflict;
- future correction exclusion;
- locator/page/Block/value tampering rejection.

Required aggregate metrics include current value, version status, available
scope, old/new Evidence, unchanged-field preservation, future leakage, conflict
detection, and no-silent-merge accuracy.

## Acceptance

1. all three official PDFs pass Manifest acquisition, parse, chunk, and exact
   Evidence-locator validation;
2. As-Of 2023-12-31 returns goodwill impairment `$495.0 million` from the
   original and excludes the future amendment;
3. As-Of 2024-02-01 returns `$414.0 million`, shows old `$495.0 million`,
   adjustment `-$81.0 million`, original `PARTIALLY_CORRECTED`, and amendment
   `CORRECTION`;
4. revenue `$968.7 million` remains citable from the original because it is not
   a corrected field;
5. As-Of after 2024-10-24 includes the supplement/confirmation without changing
   the adopted correction silently;
6. a conflicting fixture returns `CONFLICTED` and no adopted value;
7. original/correction viewers open the correct immutable PDFs, pages, and
   BBoxes and remain synchronized at desktop and mobile widths;
8. AC-02 is recorded in a human-readable acceptance report;
9. all M7/M9-M18 frozen Validators continue to pass.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m18_research_controls_sql_chart.py
uv run python scripts/validate_m19_correction_temporal_rag.py
docker compose config --quiet
```

## Completion evidence

- three official PDFs, strict Manifests, DocumentIR, correction-specific
  ChunkSets, eight Evidence locators, and MinIO byte-range content passed
  `scripts/validate_m19_correction_temporal_rag.py`;
- corpus fingerprint:
  `8bead05da6eeb07024ba4a87f8498fef860745611b0281c12828fcca7dfa0d2e`;
- config fingerprint:
  `6588055ac920fc072a9075be1ef6ee3230d768c5ec1bf77a0bab3611b8bbb153`;
- Dataset/Report/Run identities:
  `e670a286…bb3ced`, `3e0dc5a2…39ad99f`, and `fb6546d2…76ba8d`;
- 12/12 Eval Cases passed with future leakage `0.0` and no-silent-merge
  accuracy `1.0`;
- corrected/original/revenue/later-confirmation API routes and desktop/mobile
  browser states passed after a full Compose rebuild;
- 57 frontend and 299 Python tests passed, together with all frozen
  M7/M9-M15/M17/M18 Validators and the M19 Validator;
- AC-02 acceptance is recorded in
  `docs/eval/M19-correction-aware-temporal-rag.md`;
- architecture rationale is recorded in
  `docs/adr/ADR-0020-field-level-correction-resolution.md`.

## Explicit non-claims

- one real TransUnion chain does not complete the M21 final corpus or unbiased
  final test;
- manual core-field labels are permitted by PRD 33.4 and do not prove automatic
  arbitrary-table correction extraction;
- the deterministic correction query does not call an answer LLM;
- `CORRECTS` field-level scope does not imply whole-document `SUPERSEDES`;
- no legal/accounting conclusion beyond the source language is generated;
- selective multimodal Evidence, final scale, SLA/security approval, and
  document operations remain M20-M23.
