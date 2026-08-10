# ADR-0003: Manifest-Owned Immutable Document Snapshots

- Status: Accepted
- Date: 2026-07-31
- Owners: AlphaLens
- Related PRD sections: 14.1, 26.3–26.4, 27, 33.1, 37.1, 42.2, 47

## Context

M1 proved the Web → API → ResearchAnswer → Citation contract with one deterministic
public filing, but source metadata remained duplicated in Python and JSON. The filing
opened only through an external URL. AlphaLens could not prove which exact bytes a
Citation referred to, whether the source URL had changed, or whether a local PDF
response was safe for later PDF.js use.

The next boundary must provide:

- stable document identity and provenance;
- controlled acquisition without an arbitrary URL endpoint;
- byte-level source verification;
- immutable raw-file retention;
- a storage abstraction shared by the worker and API;
- content delivery without exposing object keys or filesystem paths;
- idempotent behavior when the same source is acquired repeatedly.

## Options considered

### Let the API download a URL supplied by the browser

This is simple to demo but violates the PRD's prohibition on arbitrary URLs, expands
the API's SSRF surface, couples user latency to source availability, and makes
reproducibility dependent on mutable remote content.

### Commit the fixture PDF to Git

This would make local demos easy, but mixes runtime data with source code, increases
repository size, complicates provenance and redistribution decisions, and does not
exercise the intended object-storage path.

### Store mutable files by document ID

A path such as `documents/{document_id}.pdf` is easy to address, but a remote file can
change while retaining the same URL and document ID. Overwriting would invalidate
existing Citations and experiment results.

### Use a versioned manifest and content-addressed immutable object

The manifest freezes source metadata, expected byte size, and SHA-256. A worker-owned
acquisition boundary validates the source and writes:

```text
documents/{document_id}/source/{sha256}.pdf
```

The API resolves only server-owned document IDs and derives object keys internally.

## Decision

Adopt versioned, manifest-owned acquisition and content-addressed source objects.

The worker:

- accepts a safe manifest filename, not a URL;
- allows HTTPS and exact configured hosts only;
- rejects redirects and non-public resolved addresses;
- applies timeout, maximum-size, MIME, PDF magic-byte, byte-size, and SHA-256 checks;
- uses finite transport retries;
- writes validated bytes through `DocumentObjectStore`;
- skips network access when the exact immutable object already exists.

`DocumentObjectStore` has:

- `LocalDocumentObjectStore` for deterministic tests and local development;
- `MinioDocumentObjectStore` for the Docker Compose and P0 deployment topology.

The API exposes metadata and PDF content by document ID. It supports full responses
and one byte range, returns immutable cache metadata, and never returns local paths,
credentials, or object keys.

The M1 fixture now projects `SourceDocument` from the same manifest-backed document
service. It retains the external source URL for provenance and adds an AlphaLens-owned
content URL plus actual availability state.

For M2's single-fixture boundary, the versioned manifest is the metadata catalog.
PostgreSQL remains the PRD authority for future multi-document ingestion state,
relations, parsing status, and retries; those tables will be designed when their
state transitions exist rather than as unused placeholders.

## Rationale

- SHA-256 gives a precise answer to “which bytes supported this claim?”
- Content-addressed keys make accidental overwrites visible and repeated writes
  idempotent.
- A worker-owned source boundary separates untrusted networking from request-serving
  API code.
- Exact host and public-address validation reduce SSRF risk without adding a generic
  browser or network tool.
- The protocol keeps API and worker logic independent of a specific object-store SDK.
- A local adapter keeps unit and contract tests deterministic; MinIO preserves the
  approved deployment architecture.
- Byte-range support creates the correct server contract before PDF.js is introduced.

## Consequences

### Positive

- Citation provenance now includes a verified source hash.
- Local or MinIO content can be served through one API contract.
- Repeated ingestion is observable as `ALREADY_PRESENT` and avoids a second download.
- The source PDF remains outside Git.
- Future parsing, page rendering, and evaluation can key artifacts by immutable source
  identity.

### Negative

- A changed remote file causes ingestion to fail until a new manifest/document version
  is reviewed.
- MinIO metadata integrity is application-enforced; P0 assumes one controlled ingestion
  writer per document source.
- Manifest lookup is linear and intentionally limited to the small fixture catalog.
- PostgreSQL ingestion jobs, failure history, and document relations are not yet
  implemented.

### Operational impact

- Docker images include versioned manifests but never raw PDFs.
- Compose configures API and worker to use MinIO by default.
- Local direct execution uses `data/raw/`, which is ignored by Git.
- Real network acquisition is an explicit CLI action and is not run by normal tests.

## Revisit when

- multiple ingestion workers can write the same document concurrently;
- the catalog grows beyond the vertical-slice dataset;
- PostgreSQL ingestion-job state and document relations are implemented;
- signed MinIO URLs are preferred over API streaming at measured scale;
- PDF.js measurements require multi-range or different cache behavior.
