# ADR-0016: Use structured ResearchAnswer candidates and fail-closed server validation

- Status: Accepted
- Date: 2026-08-04
- Owners: AlphaLens
- Related PRD sections: FR-070, FR-071, FR-074, 12.1, 14.7-14.9,
  35, 36, 46.5, 50.6-50.8

## Context

M14 produces validated document, artifact, market-data, and calculation tool
outputs, but intentionally stops before a generated answer. A final answer can
combine prose, numbers, dates, and source references, which introduces new
failure modes:

- a provider can invent an Evidence ID;
- a Claim can lack a Citation;
- a percentage can differ from deterministic calculation output;
- a date can refer to a future or inapplicable Filing;
- a provider can fabricate a URL, page, Block, Quote, or BBox;
- token streaming can expose invalid content before validation completes.

The P0 path must be testable in CI and Docker Compose without paid credentials
or an unverifiable cloud-model dependency.

## Options considered

### Option A: Stream free-form Markdown from a cloud model

Rejected because the frontend would receive unvalidated text and source
locators, tests would require credentials, and replay semantics would become
ambiguous.

### Option B: Let the provider output full Citation objects

Rejected because page numbers, URLs, Blocks, Quotes, and BBoxes are trusted
document metadata and must remain server-owned.

### Option C: Structured candidate plus independent server validators

Selected. The provider outputs only required section text, Claim IDs, and
Evidence IDs. The server validates the candidate and resolves all Citation
metadata.

## Decision

1. Add an independent `structured-answer-validation-v1` Config without
   changing M7-M14 identities.
2. Define one provider-neutral `AnswerProviderAdapter`.
3. Use `deterministic-offline-template-v1` by default for CI and Compose.
4. Do not claim that the offline provider is an LLM.
5. Build an immutable `AnswerInputPack` from validated `E*` document Evidence
   and `C*` calculation Evidence.
6. Permit a provider to output only section text, Claim IDs, and Evidence IDs.
7. Reject unknown, duplicated, or missing Evidence references.
8. Validate displayed numbers against values available in cited Evidence.
9. Validate displayed dates and temporal ordering against As-Of and Evidence
   metadata.
10. Assign Claim support status only after validation.
11. Resolve Citation IDs, document IDs, page numbers, Blocks, Quotes, content
    URLs, and BBoxes on the server.
12. Emit `generation.started`, `validation.completed`,
    `citation.resolved`, and one atomic `answer.completed`.
13. Do not define or emit an `answer.delta` event.
14. Keep validation failure fail-closed: the rejected candidate is retained
    only in internal validation state and is not exposed as a validated answer.

## Rationale

This design makes the most technical review-relevant failure modes explicit and
testable. It also separates model quality from correctness properties that the
server can enforce deterministically. A future cloud model can replace the
offline provider without changing frontend contracts, Citation ownership, or
validation rules.

## Consequences

### Positive

- Claim-Level Citation is machine-checkable.
- Numeric and Temporal errors can be regression-tested without a judge model.
- Provider-generated source locators cannot reach the frontend.
- CI and Compose remain credential-free and reproducible.
- SSE replay contains one validated answer object rather than partial prose.

### Negative

- Deterministic validators do not prove semantic entailment.
- The offline provider demonstrates contracts, not open-ended answer quality.
- Natural-language number parsing is deliberately bounded and must be
  versioned before expansion.
- Direct text-only online answer integration remains separate from the first
  Agent event-return acceptance path.

### Operational impact

- Answer Config and validation artifacts become versioned inputs.
- Adding a provider, numeric format, Evidence type, or validator rule requires
  a new Config and Eval.
- Task restart durability remains unchanged until the PostgreSQL Job/Task
  milestone.

## Revisit when

- a cloud or local provider passes a frozen generation Eval;
- semantic entailment validation becomes necessary;
- multilingual numeric formats exceed the deterministic parser boundary;
- direct text/temporal tasks and multimodal `V*` Evidence enter the same
  production answer path.
