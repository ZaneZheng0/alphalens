# ADR-0017: Client PDF.js Citation Navigation

- Status: Accepted
- Date: 2026-08-04
- Owners: AlphaLens

## Context

M15 returns validated document Citations with a server-owned document ID,
content URL, page index/number, Block ID, quote, and normalized BBoxes. The
frontend currently discloses those fields as text but cannot open the cited
page or verify the locator visually.

The repository already has:

- an immutable same-origin PDF content endpoint with Range support;
- a frozen M3 rendered-orientation coordinate system;
- PDF.js in the approved frontend dependency set;
- task URLs that survive browser refresh while the process-local Snapshot
  remains available.

Adding server-rendered page images would duplicate the PDF source, add another
derived-artifact identity, and bypass the already-approved PDF.js architecture.

## Decision

Render validated document Citations in the browser with PDF.js.

1. The task route query parameter `citation` owns the active Citation ID.
2. The ID is accepted only when it belongs to the current validated Snapshot.
3. PDF.js receives only the selected Citation's exact same-origin server-owned
   `contentUrl`; the returned document identity and URL must match the
   Citation before loading begins.
4. The legacy PDF.js browser runtime is dynamically imported only for an
   accepted PDF Citation. Its ES-module Worker is emitted separately and Nginx
   serves `.mjs` as `application/javascript`.
5. Only the active page is rendered; page and loading tasks are cancelled when
   selection, zoom, size, or route changes, and loaded-document destruction has
   one owner.
6. M3 normalized top-left BBoxes are projected as percentage overlays inside
   the exact rendered-page wrapper.
7. Document metadata is read through the existing document API.
8. Calculation Citations render as a calculation ledger, not as a fake PDF
   locator.
9. Invalid locator fields, unknown route IDs, unavailable content, out-of-range
   pages, or render
   failures produce explicit safe states.

## Alternatives considered

### Server-rendered page PNGs

Rejected for M16 because it creates a new image artifact pipeline and cache
identity without improving the already-valid PDF source contract.

### Embed the browser's native PDF viewer

Rejected because native viewers do not provide a portable BBox overlay or
testable page-selection contract.

### Trust provider-generated locators

Rejected by ADR-0016. M16 consumes only server-resolved M15 Citations.

### Render every page eagerly

Rejected because it wastes memory and delays the single cited-page workflow.

## Consequences

### Positive

- FR-072 becomes directly demonstrable;
- the immutable PDF remains the single source of bytes;
- overlays reuse the frozen M3 coordinate contract;
- Citation selection is shareable and refresh-restorable;
- the Viewer remains independent from answer-generation providers.

### Trade-offs

- the first PDF load downloads/parses the document in the browser;
- the PDF runtime is a separate lazy Chunk, while the Worker remains a large
  immutable browser asset;
- responsive rendering needs ResizeObserver and render cancellation;
- browser canvas behavior requires an Adapter seam for deterministic tests;
- process-local Task persistence still limits refresh after API restart.

## Follow-up

Revisit this decision if:

- PDF.js requires a content API change beyond bounded Range behavior;
- selective multimodal artifacts need a separate page-image identity;
- correction/supersession comparison requires synchronized dual viewers;
- accessibility review requires a text-layer or alternate extracted-text view.
