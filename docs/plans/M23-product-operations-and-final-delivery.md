# M23 Product Operations and Final Delivery

- Status: Completed and verified
- Started: 2026-08-06
- Completed: 2026-08-08
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Required upstream: accepted M21 final foundation and M22 unified acceptance
- Acceptance record: `docs/eval/M23-final-delivery.md`

## Objective

Finish the product-facing operations and technical review delivery layer without
turning the Admin UI into an arbitrary code-execution surface:

```text
immutable final corpus + derived artifact ledgers
→ searchable document inventory
→ uploaded/parsing/cleaning/chunking/embedding/indexed/failed projection
→ bounded Admin operation plans and failure history
→ explicit developer CLI execution for allowlisted rebuilds
→ architecture/demo/project-summary/technical-review/non-claim deliverables
→ requirement-by-requirement final acceptance matrix
```

## Frozen identity rule

ADR-0028 separates M23 execution from the accepted M22 release. Operations,
empty-volume Compose, and browser acceptance all executed from clean Git
revision:

```text
4466c66af6132ebb084ab3e23a336a2b34685715
```

The three reports bind that SHA. Their later publication commit must preserve the
embedded execution identity rather than relabeling historical evidence.

## Delivered workstreams

### A. Document inventory

- exactly 123 rows loaded from the final Corpus Manifest;
- bounded search by title, ID, company, report period, and accession;
- bounded filters for company, split, document type, source kind, parse status,
  and projected ingestion status;
- independent Source, Viewer, DocumentIR, ChunkSet, embedding, and index
  identities;
- loading, empty, unavailable, partial-build, failed, and verified states;
- artifact-derived status rather than a duplicated mutable catalog.

### B. Operations and failure history

- typed actions: `VERIFY_PIPELINE`, `REPARSE`, `RECHUNK`, `REEMBED`, `REINDEX`,
  and `DELETE`;
- synchronous bounded pipeline verification;
- explicit fixed CLI execution for four rebuild actions;
- optimistic row-versioned and idempotent PostgreSQL transitions;
- stable public failure codes and redacted details;
- immutable source deletion refusal and audit history;
- no stored command, SQL, Python, browser, path, URL, or network evaluation.

### C. Frontend Admin console

- protected `/operations` route;
- searchable inventory and selected-document inspector;
- stage rail from uploaded through indexed/failed;
- typed action drawer with safety disclosure and CSRF mutation;
- operation history, failure detail, loading/empty/error states;
- accepted desktop and 390px paths without page-level overflow.

### D. Final delivery

- final README and setup/troubleshooting guide;
- system and sequence diagrams;
- five-minute demo/video plan;
- conservative verified project highlights and technical design Q&A;
- capability/non-claim ledger;
- complete 42-FR, 7-AC, NFR, Stage 0-6, A/B/D acceptance matrix.

## Acceptance result

| Requirement | Result | Evidence |
|---|---|---|
| 123-document artifact-derived inventory | PASS | live API and Operations report |
| Guest denied; Admin mutation requires CSRF | PASS | `403` / `403` probes |
| arbitrary executable input rejected | PASS | extra field `422`; execution flags false |
| typed idempotent verify/rebuild paths | PASS | five completed actions and repeat checks |
| immutable source deletion denied | PASS | `BLOCKED / immutable_corpus_delete_denied` |
| stable failure/history contract | PASS | PostgreSQL operation ledger |
| byte-stable OpenAPI/TypeScript | PASS | double generation; recorded SHA-256 values |
| honest documentation/non-claims | PASS | delivery ledger and repository claim audit |
| empty-volume migration/restart | PASS | `M23_EMPTY_COMPOSE_ACCEPTED` |
| seven routes × desktop/mobile browser | PASS | 14 observations, zero overflow/errors |
| final validator | PASS | `M23_FINAL_DELIVERY_VALID` |

Canonical evidence:

```text
Operations fingerprint:
8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02

Empty Compose SHA-256:
2dc26b8e075ef82e0b8c24aa6e0381f7e9ac8327db8d0048398bb1108e422915

Browser SHA-256:
beb5bcfebbafaa0922dd7057a6fb27dcfd41a149e6723f608f6267f2a2ca0bd1
```

## Read-only verification

Do not rerun the sealed M22 Final Holdback. Verify stored evidence and the current
runtime with:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_final_retrieval.py
uv run python scripts/validate_m22_unified_acceptance.py
uv run python scripts/write_m23_browser_acceptance.py
uv run python scripts/validate_m23_final_delivery.py

pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
```

## Preserved boundaries

- `production_approved=false` and `production_sla_claimed=false`;
- local Admin is not enterprise IAM;
- explicit CLI is not a distributed workflow scheduler;
- real Answer LLM and real VLM remain disabled;
- rejected rerankers remain disabled;
- runtime Agent network access remains disabled;
- final-corpus deletion remains blocked;
- local Hybrid Retrieval P95 `4255.665 ms` is a disclosed miss against the
  initial `800 ms` development target, not a hidden pass.
