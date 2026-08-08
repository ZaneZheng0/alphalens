# M23 Product Operations and Final Delivery

- Status: In progress
- Started: 2026-08-06
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Required upstream: accepted M21 final foundation and M22 unified acceptance

## Objective

Finish the product-facing operations and technical review delivery layer without
turning the Admin UI into an arbitrary code-execution surface:

~~~text
immutable final corpus + derived artifact ledgers
→ searchable document inventory
→ uploaded/parsing/cleaning/chunking/embedding/indexed/failed projection
→ bounded Admin operation plans and failure history
→ explicit developer CLI execution for allowlisted rebuilds
→ architecture/demo/project-summary/technical-review/non-claim deliverables
→ requirement-by-requirement final acceptance matrix
~~~

Identity follows ADR-0028: accepted M22 reports retain their own release SHA,
while Operations, empty-volume Compose, and browser acceptance share a later
clean M23 release-execution SHA. Every final route must be measured at desktop
and 390px rather than inferred from a subset.

## Operations boundary

- The browser may create only typed, allowlisted operation records.
- The API may execute bounded artifact verification, but it never executes
  arbitrary Python, SQL, shell, browser, or network commands.
- Reparse, rechunk, re-embed, and reindex require an explicit local developer
  CLI invocation by operation ID; the CLI calls repository-owned Python
  services directly rather than evaluating a stored command string.
- Final-corpus source deletion is denied. Immutable sources and frozen labels
  are never removed through the UI; a delete request is recorded as a blocked
  operation with a stable reason code.
- Reindex publication remains immutable-index plus atomic-Alias semantics.
- Every operation is PostgreSQL-backed and records action, document, status,
  stage, timestamps, failure code, Trace ID, and bounded public detail.

## Workstreams

### A. Document inventory

- list all 123 final-corpus documents;
- search by title, document ID, company, report period, or accession;
- filter by company, split, document type, source kind, parse status, and
  projected ingestion status;
- display source/viewer/parse/chunk/embedding/index identities, parse quality,
  Parent/Child counts, event chain ownership, and immutable source links;
- expose loading, empty, unavailable, partial-build, and failed states.

### B. Operations and failure history

- typed actions: `VERIFY_PIPELINE`, `REPARSE`, `RECHUNK`, `REEMBED`, `REINDEX`,
  and `DELETE`;
- synchronous verify-only action with byte/hash checks;
- explicit CLI execution for rebuild actions;
- optimistic and idempotent operation transitions;
- immutable delete refusal;
- searchable operation/failure history and Trace-ID presentation.

### C. Frontend Admin console

- protected `/operations` route;
- searchable inventory table and selected-document inspector;
- stage rail from uploaded through indexed/failed;
- typed action drawer with safety explanation and CSRF mutation;
- operation history, failure detail, empty/error/loading states;
- desktop and 390px acceptance with no page-level overflow.

### D. Final delivery

- final README and setup/troubleshooting guide;
- architecture, task, retrieval, Citation, correction, multimodal, and
  operations diagrams;
- five-minute demo script and video shot plan;
- verified project highlights and technical design Q&A;
- capability/non-claim ledger;
- FR/AC/NFR/Stage acceptance matrix with authoritative evidence.

## Acceptance

1. inventory contains exactly the accepted 123-document corpus and derives all
   statuses from verified artifacts rather than a duplicated mutable catalog;
2. Guest users cannot read operations state and Admin mutations require CSRF;
3. no request field can become executable SQL, Python, shell, browser, path, or
   network input;
4. verify, reparse, rechunk, re-embed, and reindex have typed idempotent paths;
5. immutable final-corpus deletion is denied and audited;
6. operation failures retain stable public codes and redacted details;
7. OpenAPI and generated TypeScript remain byte-stable;
8. all delivery documents distinguish measured evidence, deterministic
   providers, disabled capabilities, and non-production boundaries;
9. final empty-volume Compose, migrations, restarts, recovery, desktop/mobile,
   console, and repository quality gates pass.

## Verification

~~~powershell
uv run pytest services/api/tests/test_document_operations.py
uv run pytest services/worker/tests/test_document_operations_executor.py
uv run python scripts/run_m23_operations_acceptance.py --write
uv run python scripts/run_m23_empty_compose_acceptance.py --write
uv run python scripts/validate_m23_final_delivery.py

uv run python scripts/export_openapi.py
pnpm generate:api-client

pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
~~~

Browser acceptance additionally records `/operations`, `/eval`, `/foundation`,
and a completed Task at desktop and 390px widths, with page-level overflow and
console errors measured rather than inferred.

## Non-claims

- the Admin console is local development operations, not enterprise IAM;
- an explicit developer CLI is not a distributed workflow scheduler;
- a successful deterministic rebuild does not approve a new parser, model, or
  index identity;
- blocked source deletion is intentional preservation of the frozen corpus,
  not support for arbitrary document lifecycle deletion;
- project completion does not imply investment-advice, cloud-SLA, or
  production-security approval.
