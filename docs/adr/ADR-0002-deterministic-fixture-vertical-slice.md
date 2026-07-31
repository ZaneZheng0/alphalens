# ADR-0002: Prove the Research Contract with a Deterministic Fixture

- Status: Accepted
- Date: 2026-07-31
- Owners: AlphaLens
- Related PRD sections: 11.8, 14.6–14.9, 36, 37, 39, 46.1

## Context

After M0, the repository had working frontend, API, worker, generated contracts, and
quality gates but no product behavior. Building parsing, persistence, retrieval,
generation, and PDF rendering simultaneously would make failures hard to localize and
would encourage the UI to depend on unstable model output.

The first product slice needs to validate:

- the task request and snapshot boundary;
- structured ResearchAnswer rendering;
- Claim-Level Citation ownership;
- source-document metadata;
- frontend claim/evidence interaction;
- explicit loading and failure states.

It must not imply that retrieval or a model has run when those capabilities do not
exist.

## Options considered

### Build ingestion and retrieval before the frontend contract

This is closer to the final system, but combines data quality, index design, retrieval,
API, and UI risk in the first product milestone.

### Mock the response only in the React application

This is fast, but does not validate FastAPI schemas, OpenAPI generation, network error
handling, or server ownership of Citation metadata.

### Serve one deterministic public-document fixture through the real API

This exercises the complete Web → API → generated client path while keeping every
answer, identifier, source locator, and failure mode reproducible.

## Decision

Implement one synchronous, immutable fixture through:

```text
POST /api/v1/research/tasks
GET  /api/v1/research/tasks/{task_id}
GET  /api/v1/citations/{citation_id}
```

The fixture uses Apple Inc.'s 2024 Form 10-K and supports one documented question.
The API returns machine-readable execution disclosure showing that retrieval and model
calls were not performed.

Citation IDs, document IDs, page locators, source URLs, and source excerpts are owned
by the server fixture. The browser renders them as plain structured data and does not
parse model Markdown.

## Consequences

### Positive

- Frontend and backend share a generated, testable contract.
- Citation interaction can be designed before PDF.js is introduced.
- Unsupported inputs fail honestly instead of receiving an unrelated canned answer.
- Future retrieval implementations have a known output target.
- Screens and README cannot accidentally claim live RAG behavior.

### Negative

- The task is synchronous and has a single fixed identifier.
- No task persistence, SSE, cancellation, retry, or worker behavior is proven.
- Fixture metadata exists in code and a provenance manifest until a real ingestion
  model becomes the source of truth.
- The official PDF opens externally instead of rendering inside AlphaLens.

## Revisit when

Replace the fixture service after the first versioned document ingestion path can
produce the same Task Snapshot, ResearchAnswer, Citation, and SourceDocument contracts.
Do not remove the fixture; retain it as a deterministic integration-test provider.
