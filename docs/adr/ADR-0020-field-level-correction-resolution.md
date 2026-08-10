# ADR-0020: Field-Level Correction Resolution

- Status: Accepted
- Date: 2026-08-05
- Owners: AlphaLens

## Context

The frozen M7/M13 temporal foundation models adjacent filings only with
evidence-backed `PROGRESSES` relations. That contract deliberately answers
which filing was available at an As-Of cutoff, but it does not decide whether
an amendment replaces a whole document, changes selected fields, confirms a
prior correction, or creates an unresolved conflict.

TransUnion's Q3 2023 Form 10-Q/A explicitly restates selected financial values
while leaving other original information unchanged. Treating every amendment
as whole-document supersession would incorrectly discard still-valid evidence,
including the original Q3 2023 revenue value. Letting an answer model or the
browser infer correction scope would also bypass stable Evidence locators and
make conflict handling non-deterministic.

## Decision

1. Keep the M7 corpus and M13 As-Of resolver immutable. Correction semantics
   live in a separate `transunion_correction_foundation_v1` corpus and
   `correction-aware-temporal-v1` policy.
2. Represent correction relations explicitly as `CORRECTS`, `SUPERSEDES`,
   `SUPPLEMENTS`, `CANCELS`, or `REFERENCES`, with a required
   `FIELD_LEVEL` or `DOCUMENT_LEVEL` scope.
3. Bind every `CorrectionItem` to a report period, field path, unit, effective
   time, normalized old/new/adjustment values, rationale, and immutable old/new
   Evidence locators.
4. Resolve effective values deterministically after first freezing the
   documents available at the requested As-Of time.
5. A field-level correction changes only listed fields. Unlisted fields remain
   citable from the original document, whose status becomes
   `PARTIALLY_CORRECTED` rather than `SUPERSEDED`.
6. Equally applicable incompatible values produce `CONFLICTED` with no adopted
   value. Array order, answer-provider output, and browser state are never used
   as tie breakers.
7. The API owns document URLs, pages, Block IDs, quotes, BBoxes, relations,
   statuses, and numeric values. The frontend only renders the validated
   response and synchronized PDF views.
8. Manual core-field annotation is permitted for this bounded acceptance
   slice. It is versioned and validated against Manifest, DocumentIR, ChunkSet,
   quote, BBox, and value evidence; it is not presented as arbitrary table
   extraction.

## Alternatives considered

### Add correction edges to the M7 corpus

Rejected because M7's accepted identity and validator intentionally permit only
`PROGRESSES`. Mutating it would invalidate M7-M13 evidence and conflate filing
availability with correction semantics.

### Treat every amendment as whole-document supersession

Rejected because the source limits the amendment to specified information.
This policy would erase valid unchanged fields and fail AC-02's distinction
between field-level correction and whole-document replacement.

### Ask an LLM or VLM to infer the adopted value at query time

Rejected for M19. The accepted values are auditable, small in number, and
require exact source identity. A generative tie breaker would weaken
reproducibility and no-silent-merge behavior without adding product value.

### Merge all available values in the browser

Rejected because it would duplicate domain logic, permit stale URL state to
change the answer, and allow unvalidated page/value data to bypass the server.

### Introduce GraphRAG for relation traversal

Rejected. The correction chain is bounded and deterministic; explicit typed
relations and a modular resolver are sufficient and remain within the approved
architecture.

## Consequences

### Positive

- AC-02 is reproducible against a real original/amendment/supplement chain;
- unchanged source evidence remains usable instead of being discarded;
- conflict, future exclusion, and duplicate-correction behavior fail closed;
- old/new/adopted values and PDF regions share one server-owned evidence chain;
- M7/M9-M18 frozen identities remain unchanged.

### Trade-offs

- each accepted correction field requires reviewed Evidence annotation;
- the current resolver is intentionally bounded to one company, one report
  period, and five audited fields;
- correction extraction quality cannot be claimed from this milestone;
- a new relation precedence rule requires a new policy version and Eval run.

## Revisit when

- M21 adds more real correction chains and independent final-test companies;
- M20 visual table extraction produces validated candidate CorrectionItems;
- a source contains overlapping partial corrections that require a reviewed
  precedence extension;
- production authentication or tenant-specific source entitlements are added.
