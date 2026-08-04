# M16 PDF Citation Navigator

- Status: Completed
- Started: 2026-08-04
- Completed: 2026-08-04

## Objective

Turn each validated M15 document Citation into an inspectable PDF evidence
surface without changing the frozen source, parser, coordinate, retrieval,
Agent, or Answer identities.

```text
validated pdf_source Citation
→ route-owned Citation selection
→ immutable same-origin PDF content URL
→ PDF.js document and cited-page render
→ normalized top-left BBox overlay
→ quote / Block / date / document dossier
```

Calculation Citations remain a deterministic ledger and never attempt to open a
PDF.

## Fixed upstream contracts

- M2 immutable PDF and single-range content API;
- M3 rendered-orientation, normalized `[0, 1]`, top-left BBoxes;
- M15 server-owned `ResolvedAnswerCitation`;
- existing React/Vite, TanStack Query, React Router, Zustand, and PDF.js stack.

M16 must not modify M2-M15 Config, Dataset, Report, or Run fingerprints.

## Frontend boundary

### Citation selection

- the task URL owns the active Citation through `?citation=<citation_id>`;
- only Citation IDs present in the current validated Snapshot are accepted;
- an absent parameter selects the first document Citation;
- an unknown parameter is replaced safely and never triggers an arbitrary URL;
- Claim cards and the Evidence Navigator consume the same controlled selection.

### PDF runtime

- PDF.js loads only the server-owned same-origin `contentUrl`;
- the content API remains the byte source and may satisfy PDF.js Range requests;
- only the active page is rendered;
- previous/next navigation stays within `1..numPages`;
- resize and zoom recompute the PDF viewport and canvas;
- render tasks and loading tasks are cancelled/destroyed on replacement.

### Coordinate projection

- M3 BBoxes are already normalized for rendered orientation;
- overlay CSS uses:

```text
left   = x0 * 100%
top    = y0 * 100%
width  = (x1 - x0) * 100%
height = (y1 - y0) * 100%
```

- overlays share the exact rendered-page wrapper dimensions;
- invalid, reversed, non-finite, or out-of-range rectangles fail closed.

### UX states

- no Citation selected;
- calculation Citation selected;
- PDF loading;
- PDF page rendering;
- PDF/content unavailable;
- invalid server locator;
- page outside the document;
- mobile internal scrolling without page-level overflow.

## Acceptance

- selecting an M15 document Citation updates the URL and opens its PDF page;
- refresh restores the same Citation and page;
- one or more BBoxes align with the rendered page at 75-150% zoom;
- the quote, Block ID, document ID, page, publication date, and source status
  remain visible beside the page;
- selecting a calculation Citation shows its deterministic calculation record;
- unknown URL Citation IDs and malformed locators fail safely;
- PDF.js loading and render work through rebuilt Compose;
- 1280px and 390px layouts have no page-level horizontal overflow;
- frontend tests cover selection, route sanitization, BBox projection,
  calculation mode, loading/error state, and PDF render Adapter behavior;
- OpenAPI remains byte-stable because M16 adds no backend schema.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m15_answer_validation.py

docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

## Explicit non-claims

- no OCR or VLM fallback;
- no table/chart semantic extraction;
- no correction-document side-by-side comparison;
- no offline PDF cache or service worker;
- no API-restart task durability;
- no production approval.

## Completion evidence

- 42 frontend tests and 237 Python tests passed;
- PDF.js is dynamically imported and emitted as an independent Vite chunk;
- Nginx serves the emitted `.mjs` Worker as `application/javascript`;
- OpenAPI and generated TypeScript remained byte-stable;
- rebuilt Compose rendered NVIDIA PDF `20 / 80` with six overlays;
- 100%/150% zoom, next/return navigation, Calculation mode, and route refresh
  passed;
- 1280px and 390px had no page-level horizontal overflow;
- browser console warning/error lists were empty;
- detailed acceptance is recorded in
  `docs/eval/M16-pdf-citation-navigation.md`.
