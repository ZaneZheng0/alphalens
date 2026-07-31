# M1 Plan: Deterministic Research Fixture Vertical Slice

- Status: Implementation complete; remote CI pending
- Date: 2026-07-31
- Branch: `feature/m1-fixture-vertical-slice`
- Related PRD sections: 11.8, 14.6–14.9, 36, 37, 39, 46.1

## Objective

Prove the smallest honest end-to-end AlphaLens product contract:

```text
React research workbench
→ FastAPI task endpoint
→ deterministic public-document fixture
→ structured ResearchAnswer
→ server-owned Citation metadata
→ claim/evidence interaction
```

This milestone validates application boundaries. It does not claim that retrieval,
generation, PDF parsing, or an agent exists.

## Fixture

Use one immutable public filing fixture:

- Company: Apple Inc. (`AAPL`)
- Document: 2024 Form 10-K
- Source: Apple Investor Relations filing PDF
- Research question: the size of the additional share repurchase authorization
  announced in May 2024
- Locator: PDF page 21, printed page 19

Only a short server-owned quote and provenance metadata are committed. The source PDF
is not downloaded or redistributed in M1.

## API contract

Implement:

```text
POST /api/v1/research/tasks
GET  /api/v1/research/tasks/{task_id}
GET  /api/v1/citations/{citation_id}
```

M1 behavior:

- `mode` is explicitly `fixture`;
- only the documented fixture query and compatible filters are accepted;
- task, trace, evidence, citation, and document identifiers are server-owned;
- the response states that no retrieval or model call occurred;
- unsupported queries, filters, task IDs, and citation IDs have explicit failure paths;
- the final answer is a structured object, never executable or untrusted Markdown.

The implementation is synchronous and process-local by design. Queueing, persistence,
SSE, cancellation, retry, and background execution remain future milestones.

## Frontend design plan

### Subject and page job

The subject is an equity-research evidence desk. The page has one job: submit the
supported research question and let the user inspect exactly which filing passage
supports the returned claim.

### Visual tokens

- Ledger ink: `#172238`
- Filing paper: `#f7f8f4`
- Exchange blue: `#3157d5`
- Evidence cyan: `#0d7f8c`
- Warning amber: `#b36b18`
- Rule gray: `#cbd3df`

Typography:

- Display and claims: Georgia / Noto Serif SC
- Interface copy: Inter-compatible system sans
- IDs, statuses, and source locators: system monospace

### Layout

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Brand / fixture boundary / API health                               │
├──────────────────────────────────────────────────────────────────────┤
│ Research query and run control                                      │
├───────────────┬───────────────────────────────┬──────────────────────┤
│ Trace ledger  │ Structured answer and claims  │ Evidence folio       │
│               │                               │ selected citation    │
└───────────────┴───────────────────────────────┴──────────────────────┘
```

Signature element: an evidence thread that visually connects each claim-level citation
chip to the selected source folio. It communicates provenance rather than decorating
the page.

The interface must include loading, empty, unsupported-query, API-error, and selected
citation states; keyboard focus and reduced-motion behavior remain supported.

## Implementation sequence

1. Add frozen Pydantic request/response schemas.
2. Add a deterministic fixture service and API routers.
3. Test supported and unsupported API paths.
4. Export OpenAPI and regenerate the TypeScript client.
5. Add the research API adapter and citation-selection store.
6. Build the three-column workbench and interaction states.
7. Add frontend tests for successful submission, citation selection, and errors.
8. Add an ADR for the deterministic fixture boundary.
9. Update README and `docs/STATUS.md`.
10. Run all repository quality gates and Docker Compose validation.

## Non-goals

- Downloading or parsing the filing PDF
- PostgreSQL persistence or migrations
- Elasticsearch indexing or querying
- Embeddings, BM25, RRF, or reranking
- LLM or model-provider calls
- Worker jobs, queues, SSE, cancellation, or retries
- PDF.js rendering or bounding-box highlighting
- Additional companies or documents

## Definition of done

- The browser can submit the supported question and render one completed structured answer.
- The claim exposes a server-issued citation and selecting it updates the evidence panel.
- The evidence panel shows the filing title, source, page locator, and server-owned quote.
- The UI clearly labels fixture mode and never claims live RAG behavior.
- Unsupported input produces actionable feedback.
- API, generated TypeScript contract, frontend consumer, and tests agree.
- Full lint, typecheck, test, build, contract drift, and Compose checks pass.
