# M3 Plan: Deterministic PDF Preflight and DocumentIR

- Status: Local verification complete; CI pending
- Date: 2026-07-31
- Branch: `feature/m3-document-ir`
- Base branch: `feature/m2-document-foundation`
- Related PRD sections: 27.3–27.4, 28, 39.4–39.5, 40.1, 47

## Objective

Add a deterministic parsing boundary behind the immutable M2 source:

```text
validated immutable PDF
→ PyMuPDF runtime/config verification
→ document and page preflight
→ page/block extraction
→ normalized top-left coordinates
→ parser-independent DocumentIR
→ content-addressed derived artifact
→ parse metadata API and UI disclosure
```

M3 proves that page identity, block text, coordinates, parser identity, and structural
quality state are reproducible. It does not add chunking, embeddings, retrieval, OCR,
table reconstruction, or model calls.

## Architecture boundary

### Shared core

- Frozen Pydantic contracts for:
  - parser identity and versioned parser configuration;
  - document/page preflight;
  - normalized rectangles;
  - page blocks and future artifacts;
  - deterministic structural-quality metrics;
  - DocumentIR and stored derived-artifact metadata.
- Canonical UTF-8 JSON serialization with sorted keys and stable float precision.
- A separate `DocumentIRStore` protocol with local filesystem and MinIO adapters.
- Server-owned derived object-key generation.

### Worker

- Accepts a safe Manifest filename, never an arbitrary URL or filesystem path.
- Resolves the exact M2 source object from the Manifest SHA-256.
- Requires the installed PyMuPDF version to match the versioned parser config.
- Opens source bytes from the configured object store.
- Extracts page identity and sorted text/image blocks with PyMuPDF.
- Standardizes block coordinates to normalized `[0, 1]` top-left rectangles.
- Produces one parser-independent DocumentIR artifact.
- Writes the artifact idempotently and reports `STORED` or `ALREADY_PRESENT`.
- Emits finite, machine-readable failures and never silently changes parser versions.

### API

- Resolves parse state only by server-owned `document_id`.
- Looks up the expected DocumentIR key from source and configured parser identity.
- Exposes a compact parse-detail endpoint rather than returning the full IR payload.
- Reports `NOT_STARTED` when source bytes exist but no matching IR artifact exists.
- Does not claim OCR, semantic layout understanding, table extraction, or retrieval.

### Frontend

- Shows source and parse states separately in the Evidence Folio.
- Shows parser version, page/block counts, structural-quality score, and deterministic
  coordinate disclosure when a matching artifact exists.
- Keeps the existing fixture answer honest: no retrieval and no model call.
- Does not render PDF pages or bounding-box highlights during M3.

## Deterministic identity

Parser fingerprint:

```text
SHA-256(
  parser_name + "\n"
  + parser_version + "\n"
  + parser_config_version + "\n"
)
```

Derived object key:

```text
documents/{document_id}/derived/document-ir/
  {source_sha256}/{parser_fingerprint}.json
```

The DocumentIR cache identity therefore changes when source bytes, parser version, or
versioned parser configuration changes.

## Coordinate contract

- `page_index` starts at `0`.
- `page_number` starts at `1`.
- `page_label` preserves the PDF page-label map when present.
- Page width and height describe the standardized unrotated page coordinate space.
- Rectangles are normalized to `[0, 1]`.
- The origin is top-left.
- Rectangle coordinates are rounded using the committed parser configuration.
- Invalid or empty rectangles are counted and omitted from trusted block output.
- Every DocumentIR and rectangle is bound to the immutable source SHA-256.

## Structural quality

M3 quality is a deterministic parser-health signal, not semantic correctness.

Inputs:

- page extraction success/failure;
- pages below the configured text-character threshold;
- text and image block counts;
- invalid/empty rectangle count;
- extracted text-character count.

Status:

- `PARSED`: all pages extracted and configured structural thresholds pass;
- `PARTIALLY_PARSED`: useful output exists, but one or more thresholds fail;
- `FAILED`: no useful DocumentIR can be produced;
- `QUARANTINED`: the PDF requires authentication or violates a parser safety boundary.

No “parser accuracy” claim is allowed until a labelled Gold Dataset exists.

## Citation locator regression

The ignored Apple 2024 Form 10-K source is used only by an opt-in local regression:

```text
PDF page number: 22
page index:      21
printed label:   19
expected quote:  the Company was authorized by the Board to purchase up to $110 billion ...
```

The regression must verify the real page-label map, text extraction, matching block,
and normalized quote rectangle before those facts are documented as passing.
Normal tests must build local PDF fixtures and never require the ignored source file.

## Failure paths

Tests must cover:

- unsafe Manifest filenames;
- missing immutable source object;
- source object conflicting with the Manifest;
- missing or invalid parser config;
- installed/configured parser-version mismatch;
- encrypted/password-protected PDFs;
- malformed PDFs;
- page extraction failures;
- invalid/empty rectangles;
- conflicting existing derived artifacts;
- missing/corrupt DocumentIR metadata;
- unknown document IDs and parse artifacts not yet produced.

## Implementation sequence

1. Add this plan and the architecture decision.
2. Add and lock the PRD-approved PyMuPDF dependency.
3. Add the versioned parser configuration.
4. Inspect the real Apple fixture before freezing page and quote facts.
5. Add shared preflight, DocumentIR, quality, and derived-storage contracts.
6. Add local and MinIO `DocumentIRStore` adapters.
7. Add deterministic Worker parser, parse service, and explicit CLI.
8. Add parse-detail API and contract tests.
9. Add Citation locator unit and opt-in real-source regression tests.
10. Add minimal frontend parse-state presentation and tests.
11. Regenerate OpenAPI and TypeScript declarations.
12. Update Compose, README, status, and operational instructions.
13. Run full repository checks plus local and MinIO parse smoke tests.

## Non-goals

- MinerU, PaddleOCR, Docling, VLM, OCR, or parser routing
- page screenshots, PDF.js, or interactive bounding-box highlighting
- table HTML/Markdown/Cell Matrix reconstruction
- chunking, parent-child nodes, embedding, or Elasticsearch indexing
- BM25, Dense retrieval, RRF, reranking, or Context Compiler
- PostgreSQL ingestion-job persistence, task queues, or SSE
- LLM calls, Agent workflows, or arbitrary URL/path/tool execution
- committing source PDFs or runtime-derived artifacts

## Definition of done

- Runtime PyMuPDF and parser config identities are exact and versioned.
- Repeated parsing of the same source produces identical canonical DocumentIR bytes.
- Local and MinIO writes are immutable and idempotent.
- Page index, page number, page label, rotation, block order, and normalized BBox are
  explicit and validated.
- Parse quality and failure state are deterministic and honestly documented.
- The API and UI disclose whether a matching parse artifact exists.
- The Apple fixture locator passes the opt-in real-source regression.
- Tests do not require live networking, MinIO, or a paid service.
- Lint, typecheck, tests, build, contract drift, Compose validation, and Docker image
  builds pass.
