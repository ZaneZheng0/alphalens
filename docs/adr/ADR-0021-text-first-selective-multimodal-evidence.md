# ADR-0021: Text-First Selective Multimodal Evidence

- Status: Accepted
- Date: 2026-08-05
- Owners: AlphaLens

## Context

The accepted M3-M19 path already provides immutable PDFs, deterministic
DocumentIR, Parent-Child text units, temporal retrieval, correction-aware
Evidence, and server-owned PDF locators. It does not yet prove AC-04 for
questions whose answer depends on chart geometry or table structure that is
not completely represented by extracted text.

Rendering every page, building a visual vector index for every PDF, or calling
a VLM before text retrieval would increase cost and non-determinism while
weakening the existing text Evidence path. Allowing a model or browser to
invent chart values, page numbers, or coordinates would also bypass the
server-side Citation and Numeric validation boundary.

The Apple 2024 Form 10-K stock-performance page is a useful bounded acceptance
fixture because the same page contains:

- nearby explanatory text;
- a five-year cumulative-return chart;
- an authoritative source table;
- three September 2024 values that can be cross-validated exactly.

## Decision

1. Preserve the existing text retrieval path as the default. Multimodal work is
   triggered only by explicit chart/table intent, scanned or low-text pages,
   insufficient text coverage, or incomplete table structure.
2. Resolve at most one target page for the P0 query path and allow at most one
   visual Provider call per query.
3. Keep visual artifacts outside the frozen DocumentIR identity:

   ~~~text
   Source SHA-256
   → DocumentIR SHA-256
   → Renderer fingerprint
   → Artifact ID
   → Asset SHA-256
   ~~~

4. Store immutable page, chart, and table PNG objects in local development
   storage and MinIO under content-addressed keys. Repeated rendering must
   produce the same bytes and return `created=false`.
5. Treat the table representation as authoritative for numeric acceptance.
   Every displayed chart value must map to one accepted row/column Cell on the
   same page. A VLM prediction without an exact Cell match is rejected.
6. Keep Provider behavior behind an Adapter. M20 uses
   `deterministic-offline-visual-acceptance-v1`; `real_vlm_enabled=false`
   and `model_called=false`.
7. Preserve text Evidence and the immutable PDF for every visual failure.
   Prediction, unsupported period/series, missing artifact, rendering failure,
   or validation failure returns no unverified answer value. The historical
   source table may remain visible as Evidence but is never presented as a
   predicted or validated answer.
8. The API owns Artifact identities, content URLs, page indexes, BBoxes,
   headers, units, table Cells, and validated values. React renders structured
   data and never executes server-provided HTML.
9. Do not mutate M3, M7, M9-M19 artifact identities. M20 has an independent
   config, ArtifactSet, Dataset, Report, and Validator.

## Alternatives considered

### Render and index every PDF page

Rejected for P0. Most questions are answerable through text, the storage and
index cost is unnecessary, and full-page visual retrieval would make it harder
to explain why a visual call occurred.

### VLM-first document question answering

Rejected because it discards the accepted text retrieval path and cannot by
itself prove exact numeric, page, or Cell identity.

### Let the browser crop screenshots and parse values

Rejected because viewport state would affect Evidence identity and untrusted
client code could bypass server validation.

### Add chart/table nodes to DocumentIR

Rejected for M20 because DocumentIR is a frozen parser artifact. Derived visual
objects require an independent renderer identity and lifecycle.

### Add GraphRAG for visual relations

Rejected. One target page, explicit Artifact types, and deterministic Cell
links are sufficient; a graph system would add complexity without improving
the bounded acceptance case.

## Consequences

### Positive

- text-only questions make zero visual calls;
- visual cost and latency have an explicit one-page/one-call ceiling;
- chart numbers can be audited against exact table Cells;
- rendering, storage, API, Eval, and frontend use one immutable identity chain;
- visual failure is visible and does not erase text Evidence;
- AC-04 is reproducible without claiming an unevaluated VLM.

### Trade-offs

- the accepted source is one Apple page and not a general chart-understanding
  benchmark;
- table/legend structure is manually reviewed for the bounded fixture;
- scanned-page and tampered-value Cases are deterministic adversarial variants;
- real VLM quality, OCR quality, and cross-document visual retrieval remain
  unevaluated;
- the one-page limit may require a new version for questions that genuinely
  span multiple visual pages.

## Revisit when

- M21 introduces independent multimodal companies and a final-test split;
- a real VLM or OCR candidate has a pinned runtime and passes M22 gates;
- product requirements need multi-page visual comparison;
- a renderer, parser, or Artifact schema change requires a new identity
  version.
