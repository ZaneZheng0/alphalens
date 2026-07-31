# ADR-0004: Deterministic PyMuPDF Fast Path and Parser-Independent DocumentIR

- Status: Accepted
- Date: 2026-07-31
- Owners: AlphaLens
- Related PRD sections: 27.3–27.4, 28, 39.4, 40.1, 47

## Context

M2 fixes the exact source PDF bytes with a versioned Manifest, SHA-256, and immutable
object key. Downstream RAG work still cannot begin safely because page identity, text
blocks, reading order, parser version, and coordinates have not been made
deterministic.

The PRD describes multiple eventual parsers, but introducing MinerU, OCR, table
reconstruction, or parser routing before a stable intermediate representation would:

- make every downstream module depend on parser-specific output;
- add large runtime and model dependencies before the fast path is measured;
- make Citation page and rectangle regressions hard to isolate;
- blur the boundary between deterministic extraction and semantic interpretation.

M3 needs one narrow path that can prove the parser contract without claiming the
entire P0 parsing stack is complete.

## Options considered

### Expose raw PyMuPDF dictionaries directly

This minimizes transformation code, but couples chunking, retrieval, API schemas, and
evaluation to one library's private output shape. Parser replacement would become a
cross-system migration.

### Add the complete PRD parser router now

PyMuPDF, MinerU, PaddleOCR, and selective VLM routing would make for a larger demo, but
it introduces heavy dependencies, non-deterministic model behavior, GPU/runtime
requirements, and several unmeasured fallback thresholds at once.

### Parse inside the request-serving API

This avoids a separate command, but moves CPU- and memory-heavy document work onto
request latency, complicates retries, and weakens the existing API/Worker boundary.

### Use an exact PyMuPDF version behind a parser-independent DocumentIR

PyMuPDF is explicitly approved by the PRD for preflight, page identity, coordinates,
and the fast text path. The Worker can normalize its output into a stable contract,
while future parsers implement the same DocumentIR boundary.

## Decision

Use exact PyMuPDF `1.28.0` in M3 as the only parser implementation.

The committed parser configuration records:

- parser and config schema versions;
- exact runtime parser version;
- block extraction and reading-order settings;
- coordinate system and precision;
- deterministic structural-quality thresholds and weights.

The Worker must fail closed when the installed PyMuPDF version differs from the
configured version.

PyMuPDF output is normalized into:

```text
DocumentIR
→ DocumentPreflight
→ PageIR
→ BlockIR
→ ArtifactIR
```

`ArtifactIR` is part of the stable contract but remains empty in M3 because page
images, tables, and extracted assets are non-goals.

Coordinates use normalized `[0, 1]`, top-left rectangles. Internal page indexes start
at zero, user-facing page numbers start at one, page labels are preserved separately,
and rotation is standardized server-side.

Canonical DocumentIR JSON:

- contains no wall-clock timestamp;
- uses sorted keys and stable compact separators;
- rounds normalized coordinates and quality values to committed precision;
- is bound to the source SHA-256 and parser fingerprint.

Derived DocumentIR uses a separate storage protocol rather than weakening the M2
PDF-only `DocumentObjectStore`.

```text
documents/{document_id}/derived/document-ir/
  {source_sha256}/{parser_fingerprint}.json
```

Local filesystem and MinIO adapters store immutable metadata and reject conflicting
bytes at an existing key.

The structural-quality score is an engineering signal based only on page extraction,
minimum text coverage, and rectangle validity. It is never described as semantic
parser accuracy.

## Rationale

- An exact parser version makes local, CI, Docker, and technical review-demo behavior
  reproducible.
- A parser-independent IR protects future chunking and retrieval from parser churn.
- Source hash plus parser fingerprint implements the PRD parse-cache identity without
  mutable overwrite semantics.
- A separate derived store preserves the stronger PDF-only source-store invariants.
- Worker execution keeps parsing outside request-serving latency.
- Deterministic quality metrics expose fallback candidates without pretending that M3
  contains a Gold Dataset or semantic parser benchmark.

## Consequences

### Positive

- The same source and config can be proven to produce identical DocumentIR bytes.
- Page and rectangle facts become testable before PDF.js is introduced.
- Future MinerU/OCR implementations can target the same IR.
- API and UI can distinguish source validation from parse completion.
- Derived artifacts remain immutable and traceable to source and parser identity.

### Negative

- PyMuPDF's reading order is a deterministic heuristic, not full layout semantics.
- Complex tables and scanned pages can be marked partial but are not repaired in M3.
- Exact version enforcement requires an explicit config update during upgrades.
- Full DocumentIR JSON can be larger than compact parse metadata exposed by the API.

### Operational impact

- Python Worker and shared Docker image include PyMuPDF.
- Docker images include the committed parser config.
- API and Worker require the same parser-config path to calculate the expected
  fingerprint.
- Runtime DocumentIR files remain outside Git in local storage or MinIO.

## Revisit when

- a labelled parser Gold Dataset exists;
- MinerU or OCR fallback is introduced;
- table and image artifacts are materialized;
- multi-writer concurrency requires stronger MinIO conditional-write semantics;
- PDF.js requires page-level DocumentIR endpoints or pre-rendered page assets.
