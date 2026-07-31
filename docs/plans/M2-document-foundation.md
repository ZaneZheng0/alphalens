# M2 Plan: Reproducible Document Foundation

- Status: Locally complete; GitHub Actions pending
- Date: 2026-07-31
- Branch: `feature/m2-document-foundation`
- Base branch: `feature/m1-fixture-vertical-slice`
- Related PRD sections: 14.1, 26.3–26.4, 27, 33.1, 37.1, 42.2, 46.1, 47

## Objective

Replace the M1 filing's hard-coded source projection with a reproducible document
foundation:

```text
versioned manifest
→ controlled HTTPS acquisition in the worker
→ streamed SHA-256 verification
→ immutable content-addressed object
→ document metadata API
→ validated PDF content API
→ existing ResearchAnswer and Citation contract
```

M2 proves document identity, provenance, and content access. It does not parse or
retrieve document text.

## Architecture boundary

### Shared core

- Frozen Pydantic models for public-document manifests and stored object metadata.
- A `DocumentObjectStore` protocol.
- A local filesystem adapter for deterministic tests and local fallback.
- A MinIO adapter for the PRD-approved deployment topology.
- Server-owned object-key generation and identifier validation.

### Worker

- Loads manifests only from the configured manifest directory.
- Accepts a manifest filename, never an arbitrary source URL.
- Allows HTTPS sources only from configured hosts.
- Rejects redirects, unsafe resolved addresses, invalid MIME, oversized files, and
  non-PDF magic bytes.
- Streams the source into a temporary file while calculating SHA-256.
- Requires the calculated digest to match the versioned manifest.
- Writes the validated file to immutable object storage.
- Uses finite attempts and never retries indefinitely.

### API

- Resolves document metadata from the configured versioned manifest catalog.
- Checks object availability through the object-store adapter.
- Exposes:

```text
GET /api/v1/documents/{document_id}
GET /api/v1/documents/{document_id}/content
```

- Resolves content only from a server-owned `document_id`.
- Never accepts a filesystem path or URL from the request.
- Returns validated PDF MIME and immutable cache metadata.
- Supports one RFC 7233 byte range, which prepares the contract for later PDF.js use.
- Returns an explicit error when metadata exists but the immutable object is absent.

### Existing fixture

- Keeps the deterministic answer, Claim, Citation, and execution disclosure.
- Builds `SourceDocument` from the same manifest catalog used by the Document API.
- Keeps the source URL for provenance while adding an AlphaLens-owned content endpoint.
- Continues to state that no retrieval or model call occurred.

## Storage decision

Use a protocol with two adapters:

1. `LocalDocumentObjectStore` for isolated unit/API tests and a no-infrastructure local
   mode.
2. `MinioDocumentObjectStore` for Docker Compose and the PRD deployment stack.

Object keys are content addressed:

```text
documents/{document_id}/source/{sha256}.pdf
```

An existing key is only accepted when its stored SHA-256 and size agree. Original
documents are never overwritten.

PostgreSQL remains the target authority for multi-document metadata and relations.
M2 intentionally uses the versioned manifest as the small fixture catalog; adding a
database schema before parsing and ingestion-job state exist would create unused
persistence contracts.

## Manifest contract

The M2 manifest must include:

- stable `document_id`;
- company, title, document type, and publication date;
- trusted source name and HTTPS URL;
- exact allowed host;
- expected media type;
- expected byte-level SHA-256;
- safe display filename;
- optional fixture citation locator;
- explicit capability disclosure.

Runtime booleans such as `downloaded` do not belong in the versioned manifest. Runtime
availability is derived from object storage.

## Failure paths

Tests must cover:

- unknown manifest and document IDs;
- unsafe manifest filenames and object keys;
- non-HTTPS or non-allowlisted sources;
- redirect attempts;
- private/reserved source addresses;
- invalid `Content-Type`;
- oversized payloads;
- invalid PDF magic bytes;
- SHA-256 mismatch;
- existing immutable object with conflicting metadata;
- missing document content;
- valid, invalid, unsatisfiable, and multi-range requests.

## Implementation sequence

1. Add the plan and ADR.
2. Add core manifest, object metadata, protocol, local adapter, and MinIO adapter.
3. Add worker source policy, downloader, acquisition service, and CLI.
4. Verify the Apple filing once and freeze its SHA-256 in the manifest.
5. Add API settings, manifest catalog, document service, and routes.
6. Project the M1 `SourceDocument` from the catalog.
7. Add the local snapshot link and provenance status to the Evidence Folio.
8. Regenerate OpenAPI and the TypeScript client.
9. Add unit, API, worker, and frontend tests.
10. Update Compose, README, status, and operational instructions.
11. Run all repository checks and a real controlled acquisition smoke test.

## Non-goals

- PDF parsing, OCR, DocumentIR, page images, or bounding boxes
- Chunking, embedding, Elasticsearch, BM25, Dense retrieval, RRF, or reranking
- PostgreSQL document relations or ingestion-job persistence
- User uploads or an ingestion HTTP endpoint
- Arbitrary URL, path, network, shell, or code-execution tools
- LLM calls, agent orchestration, SSE, or background task queues
- Committing the source PDF or other downloaded runtime data

## Definition of done

- The versioned Apple manifest has a verified SHA-256.
- The worker can acquire the allowlisted filing and idempotently store it.
- The API reports document provenance and actual content availability.
- Full and single-range PDF responses are correct and never disclose local paths.
- The M1 Citation resolves to the manifest-backed document and local content URL.
- Tests do not require a live source, MinIO, or paid service.
- The real acquisition smoke test is opt-in and its downloaded file remains ignored.
- Lint, typecheck, tests, build, contract drift, and Compose validation pass.
