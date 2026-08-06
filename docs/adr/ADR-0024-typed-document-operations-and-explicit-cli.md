# ADR-0024: Typed document operations and explicit local CLI

- Status: Accepted
- Date: 2026-08-06
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M23-product-operations-and-final-delivery.md`

## Context

The PRD requires a searchable document inventory, ingestion status, reprocess
controls, and failure history. A convenient but unsafe implementation would let
an Admin page submit shell commands, Python snippets, paths, SQL, or arbitrary
network targets to a Worker. That would turn a local RAG demo into a general
remote-code-execution surface and make the product boundary impossible to
defend in an technical review.

Final-corpus sources, labels, vector identities, and physical indexes are also
immutable acceptance artifacts. Reprocessing must verify or reproduce those
identities; it must not silently approve drift.

## Decision

1. The browser may submit only one enum action: `VERIFY_PIPELINE`, `REPARSE`,
   `RECHUNK`, `REEMBED`, `REINDEX`, or `DELETE`.
2. Operation request schemas reject every extra field. No command, SQL, Python,
   path, browser, network, model, or provider input is accepted.
3. `VERIFY_PIPELINE` is the only API-executed action and performs bounded local
   hash/identity verification.
4. Reparse, rechunk, re-embed, and reindex create PostgreSQL-backed `QUEUED`
   records and require an explicit developer invocation of
   `scripts/run_m23_document_operation.py --operation-id ...`.
5. The CLI dispatches directly to repository-owned Python services by the
   stored enum. It never evaluates a stored command string.
6. Reparse and rechunk must reproduce the frozen DocumentIR and ChunkSet bytes;
   drift produces a stable failure code.
7. Re-embed verifies or publishes the complete selected-Qwen final-corpus
   Manifest. Reindex uses a new immutable physical index plus atomic Alias
   publication.
8. Final-corpus deletion is always recorded as `BLOCKED` with
   `immutable_corpus_delete_denied`; no source bytes are removed.
9. Every action is idempotent by `Idempotency-Key` and records action, document,
   status, stage, Trace ID, timestamps, row version, failure code, and bounded
   public detail.
10. Operations remain disabled in a `production` environment and explicitly
    report runtime-network and production-approval flags as false.

## Consequences

### Positive

- the operations console demonstrates lifecycle engineering without exposing
  arbitrary execution;
- immutable corpus and index identities remain fail-closed;
- API, UI, CLI, PostgreSQL history, and generated OpenAPI share one typed
  contract;
- failed and blocked operations remain inspectable and replay-safe.

### Negative

- rebuild actions are not one-click browser jobs;
- the local developer must run a second command for queued operations;
- re-embed and reindex are corpus-wide because the accepted Manifest and Alias
  represent complete identities, not mutable per-document patches;
- this is not a distributed workflow scheduler or enterprise document-lifecycle
  system.

### Operational impact

- migrations must be applied before the Operations API is enabled;
- OpenAPI must be regenerated whenever action or response schemas change;
- live acceptance must prove Guest denial, CSRF, extra-field rejection,
  idempotency, all four fixed CLI paths, and immutable delete refusal.

## Revisit when

- a trusted distributed scheduler with signed job specifications is required;
- per-document incremental embeddings and index updates receive their own
  immutable identity design and acceptance gate;
- source retention policy changes through an explicitly approved corpus
  versioning workflow.

