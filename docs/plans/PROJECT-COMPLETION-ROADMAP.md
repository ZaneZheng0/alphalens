# AlphaLens Project Completion Roadmap

- Status: Active
- Audit baseline commit: `aebc4a4` (M18 Research Controls / SQL Market / Chart)
- Current completed milestone: M20 Selective Multimodal Evidence
- Audited on: 2026-08-05
- Product source of truth: `AlphaLens_PRD_v2.0.md`

## Completion definition

The project is complete only when current repository and runtime evidence prove:

1. every PRD P0 Functional Requirement and AC-01 through AC-07;
2. the explicitly selected A/B/D growth paths:
   - A: correction-aware Temporal / Version RAG;
   - B: bounded Agentic RAG with durable execution;
   - D: selective multimodal Evidence and fail-safe fallback;
3. the Stage 5/6 deliverables: Eval Dashboard, Bad Cases, ablations,
   performance/security/recovery evidence, README, architecture, demo, resume,
   and technical review material;
4. the PRD final data scope, or an explicit user-approved PRD amendment. The
   current two-company foundation must not be silently described as the PRD
   target of 8-12 companies, 100-180 documents, and 20-40 event chains;
5. a requirement-by-requirement final acceptance matrix backed by tests,
   immutable artifacts, runtime probes, and browser evidence.

## M20 current foundation

M0-M20 prove the following foundation:

- reproducible Manifest acquisition, immutable PDF bytes, PyMuPDF DocumentIR,
  Parent-Child Context Units, selected-Qwen vectors, Elasticsearch, BM25,
  Dense, application RRF, and an explicit `NO_RERANKER_PASSED` gate;
- bounded AAPL/NVDA retrieval, As-Of/future exclusion, evidence-backed
  `PROGRESSES`, four Typed Tools, deterministic market calculation, durable
  PostgreSQL SSE, structured ResearchAnswer, server-owned Citations, and
  Citation/Numeric/Temporal validation;
- route-restorable PDF.js Citation navigation and normalized BBox overlays;
- leased independent Worker execution, bounded retry/cancellation, Task history,
  real Worker/API restart recovery, and dual-Worker lease exclusion;
- persisted research controls and normalized QueryBundle audit, privilege-separated
  read-only SQL market queries, bounded event windows, server-authoritative
  ECharts, Task lineage, rerun, and safe failed-step checkpoint reuse;
- a separate real TransUnion original/amendment/supplement chain, deterministic
  field-level effective values, unchanged-field preservation, conflict refusal,
  and synchronized old/new PDF Evidence;
- text-first one-page/one-call visual routing, immutable page/chart/table
  Artifacts, exact chart-to-table Cell validation, explicit failure fallback,
  and PDF.js chart BBox;
- 63 frontend tests, 321 Python tests, frozen M7/M9-M15/M17-M20 Validators,
  and six-service Docker Compose acceptance.

This is a strong vertical slice, not the completed PRD.

## Functional requirement audit

Legend:

- ✅ verified by the M18 foundation;
- 🧪 partially implemented or bounded more narrowly than the PRD;
- ⬜ missing as a product capability.

| Requirement | Baseline | Remaining proof | Target |
|---|---|---|---|
| FR-001 Natural-language input | ✅ | Enter/Shift+Enter, submit, cancel, rerun, and failure paths verified | maintained |
| FR-002 Structured filters | ✅ | company/time/event/document/benchmark/window selectors submitted, persisted, restored, and displayed | maintained |
| FR-003 Example questions | ✅ | chart, correction, unchanged-field, later-confirmation, clarification, and no-document examples | maintained |
| FR-010 Route classification | ✅ | four bounded routes, trace, deterministic fallback | maintained |
| FR-011 Entity/time recognition | 🧪 | broader aliases, relative year/report period, uncertainty UX | M18/M21 |
| FR-020 Metadata filter | ✅ | bounded fields and applicable-document hard scope | maintained |
| FR-021 BM25 + Dense | ✅ | independent live lanes, Top-K, score, timing | maintained |
| FR-022 RRF | ✅ | contribution and pre/post ranking provenance | maintained |
| FR-023 Reranker | 🧪 | selectable ablation surface; no candidate may be enabled without a passing gate | M22 |
| FR-024 Parent-Child | ✅ | text Parents remain primary context and M20 adds same-page table title/unit/Artifact context without mutating Chunk identities | maintained |
| FR-030 Event timeline | ✅ | real original/correction/supplement availability timeline plus typed relation summaries | maintained |
| FR-031 Version status | ✅ | APPLICABLE/PARTIALLY_CORRECTED/SUPERSEDED/CORRECTION/CONFLICTED/UNKNOWN implemented and evaluated | maintained |
| FR-032 Correction relation | ✅ | typed relation scope and CorrectionItem with stable old/new Evidence | maintained |
| FR-033 Conflict disclosure | ✅ | old/new/adopted values, adjustment, sources, rationale, and no-silent-merge refusal | maintained |
| FR-040 Typed Agent tools | ✅ | durable four-tool execution includes privilege-separated SQL market query | maintained |
| FR-041 Agent bounds | ✅ | four calls, rewrite/retrieval limits, timeouts | maintained |
| FR-042 Execution timeline | ✅ | state/tool/arguments/output/timing/retry/error without hidden reasoning | maintained |
| FR-043 Cancel and retry | ✅ | durable cancellation, whole-task rerun, failed-step retry, lineage, and checkpoint reuse verified | maintained |
| FR-044 SQL safety | ✅ | read-only DB role, allowlisted parameterized template, timeout/row cap/audit logging | maintained |
| FR-050 Event windows | ✅ | 5/10/20 and bounded custom 1-20 session windows | maintained |
| FR-051 Market chart | ✅ | ECharts price/benchmark/event/window/cumulative/excess interactions and failure isolation | maintained |
| FR-052 Calculation disclosure | ✅ | prices, adjustment, formula, benchmark, audit, and missing-data policy | maintained |
| FR-060 Selective multimodal trigger | ✅ | explicit text-first routing, page-quality/coverage reasons, one-page/one-call boundary, and zero-call text path | maintained |
| FR-061 Table Evidence | ✅ | structured React table, immutable screenshot, headers, unit/caption, page, section, Artifact, and BBox | maintained |
| FR-062 Chart Evidence card | ✅ | immutable image, title, series/legend, validated result, nearby text, source entry, and Artifact identity | maintained |
| FR-063 Region highlight | ✅ | text, correction, chart, and table server-owned normalized BBoxes render in PDF.js or Evidence cards | maintained |
| FR-064 Multimodal fallback | ✅ | text Evidence, PDF, and labelled historical table remain available; visual failure exposes status with no unverified answer value | maintained |
| FR-070 Structured answer | ✅ | six required sections plus limitations | maintained |
| FR-071 Claim Citation | ✅ | claim-level server-resolved Citations | maintained |
| FR-072 PDF location | ✅ | page, quote, context, version, BBox, refresh | maintained |
| FR-073 Old/new comparison | ✅ | synchronized original/correction PDF.js viewers, shared controls, independent BBoxes, and field redline | maintained |
| FR-074 Abstention | 🧪 | prediction/refusal/clarification/no-document/conflict and multimodal failure exist; incomplete-year and unified adversarial acceptance remain | M22 |
| FR-080 Query debug | ✅ | normalized entity/time/route ledger | maintained |
| FR-081 Retrieval debug | ✅ | BM25/Dense/RRF/reranker audit/filter/chunk/timing | maintained |
| FR-082 Strategy comparison | 🧪 | frozen audit cards exist; one interactive ablation comparator remains | M22 |
| FR-083 Trace | 🧪 | durable route/retrieval/tool/answer/validation history exists; token/cost remain | M22 |
| FR-090 Eval version | 🧪 | frozen artifacts exist; unify parser/retrieval/prompt/model/run metadata | M22 |
| FR-091 Eval metrics | 🧪 | retrieval/temporal/agent/answer/multimodal and abstention metrics exist; unified latency and cost remain | M22 |
| FR-092 Bad Case | ⬜ | filtering, expected/actual evidence, answer, notes | M22 |
| FR-100 Document list | ⬜ | searchable document/version/parse/chunk table | M23 |
| FR-101 Ingestion status | ⬜ | durable uploaded→indexed/failed pipeline status | M17/M23 |
| FR-102 Reprocess/index | ⬜ | development-only safe reparse/rechunk/reembed/reindex/failure log controls | M23 |

## Acceptance audit

| Acceptance | Baseline | Gap | Target |
|---|---|---|---|
| AC-01 Basic retrieval | ✅ | maintain through scaled corpus | M21 regression |
| AC-02 Temporal correction | ✅ | real TransUnion chain, field-level effective value, unchanged-field preservation, conflict refusal, and synchronized PDF comparison | maintained |
| AC-03 Agent calculation | ✅ | durable SQL-backed calculation, audit, result, and chart accepted | maintained |
| AC-04 Multimodal | ✅ | Apple PDF 23 chart/table region, exact Cell-validated 430/210/322, and explicit visual failure accepted | maintained |
| AC-05 Citation | ✅ | document, calculation, correction, and visual Evidence locators remain server-owned and validated | maintained |
| AC-06 No-answer | 🧪 | conflict, no-document, clarification, prediction, and visual failure exist; parse failure and incomplete-year unified acceptance remain | M22 |
| AC-07 Frontend engineering | 🧪 | durable recovery is visible; Trace-ID errors, user/debug isolation, and non-blocking charts remain | M18/M22 |

## Non-functional and scope gaps

- The indexed M7 retrieval scope is 2 companies / 10 filings and M19 adds one
  bounded 3-filing TransUnion correction chain; both remain below final scope.
- Task/Event/Tool/Job/Attempt state is durable in PostgreSQL and the independent
  Worker executes leased jobs; the accepted architecture remains single-node.
- Market data is now a privilege-separated PostgreSQL query tool, but the
  dataset remains a committed immutable offline fixture rather than a live feed.
- Functional restart-recovery and dual-Worker exclusion are accepted, but no
  measured P50/P95 throughput, SLA, cost, or rate-limit report exists.
- No Guest/Admin isolation, CSRF/rate-limit layer, or authenticated Debug/Eval
  boundary exists.
- Prompt-injection and indirect-document attack cases are not yet a dedicated
  adversarial safety suite.
- Page/chart/table Artifacts and deterministic visual fallback now exist, but no
  real VLM has passed a gate. Unified Eval Dashboard, Bad Case workflow, and a
  final company/event-chain-isolated split remain unavailable.

## Frozen remaining milestones

### M17 Durable Task and Job Execution — completed 2026-08-05

- PostgreSQL schema and Alembic migrations for tasks, events, tool calls, jobs,
  attempts, leases, and idempotency keys;
- API writes one durable Task + Job transaction and no longer owns background
  execution in a thread pool;
- independent Worker claims with `FOR UPDATE SKIP LOCKED`, heartbeat/lease,
  bounded retry, cancellation, stale-lease recovery, and at-least-once semantics;
- ordered durable SSE replay and API/Worker restart acceptance;
- task history foundation and explicit retrying/recovered audit states.

Verified by 42 frontend tests, 252 Python tests, concurrent Snapshot stress,
normal execution, Worker kill/recovery, API restart, queued/running cancellation,
idempotency/history, dual-Worker lease exclusion, and the M17 Compose Validator.

### M18 Research Controls, SQL Market Tool, and Chart — completed 2026-08-05

- structured filters and normalized QueryBundle UX;
- PostgreSQL market/calendar/index tables and parameterized read-only templates;
- 5/10/20/custom bounded windows, deterministic missing-session policy, richer
  Calculation Evidence, and ECharts event-return visualization;
- whole-task rerun, failed-step retry policy, task history UI, and Trace-ID error
  presentation.

Verified by 52 frontend tests, 278 Python tests, all M7/M9-M15/M17/M18
Validators, reader-role DML/DDL/temp privilege probes, 20-session SQL-backed
Compose execution, timeout/row-cap failures, rerun and failed-step lineage,
desktop/mobile browser acceptance, and byte-stable OpenAPI generation.

### M19 Correction-Aware Temporal RAG — completed 2026-08-05

- real public original/correction/supplement documents;
- version statuses, `CorrectionItem`, conflict policy, effective-value resolver,
  old/new Claim evidence, and no-silent-merge behavior;
- synchronized original/correction PDF comparison;
- frozen Temporal correction Eval and AC-02 acceptance.

Verified by 57 frontend tests, 299 Python tests, all frozen
M7/M9-M15/M17-M19 Validators, three source/DocumentIR/ChunkSet chains, eight
exact Evidence locators, 12/12 correction Cases with zero future leakage,
byte-range PDF probes, desktop/mobile browser acceptance, byte-stable OpenAPI,
and a clean six-service Compose rebuild. This remains a bounded manually
audited correction slice, not automatic arbitrary-table extraction or final
data scale.

### M20 Selective Multimodal Evidence — completed 2026-08-05

- page/table/chart Artifact identities and immutable derived storage;
- text-first trigger policy, targeted page rendering, optional VLM Adapter, and
  deterministic offline acceptance provider;
- table/chart Evidence cards, visual BBoxes, validated numeric extraction, and
  explicit fallback without fabricated numbers;
- Multimodal Eval and AC-04 acceptance.

Verified by 63 frontend tests, 321 Python tests, all frozen
M7/M9-M15/M17-M20 Validators, byte-stable OpenAPI generation, deterministic
local/MinIO page/chart/table PNGs, exact 430/210/322 Cell mapping, PNG/PDF Range
probes, and chart/text-only/visual-failure desktop/mobile browser acceptance.
The accepted source remains one reviewed Apple page; real VLM and production
approval remain disabled.

### M21 Final Corpus and Split

- reach the PRD data scope: 8-12 companies, 3 industries, 100-180 documents,
  20-40 repurchase/correction event chains, market calendar, and industry
  benchmarks;
- at least one correction chain, market calculation, multimodal question, and
  abstention case in the final demo set;
- approximately 200 stable-Evidence Cases with company/event-chain isolated
  development, held-out, and adversarial splits;
- immutable corpus/index/eval identities and no hidden tuning on final cases.

### M22 Eval, Ablation, Performance, Security, and Observability

- unified Eval Dashboard, Bad Case inspector, human notes, and strategy
  comparator;
- Chunk/Retrieval/Embedding/Reranker/Context/Model/Multimodal ablations;
- measured P50/P95, concurrent-task, cancellation, lease recovery, SSE resume,
  index/update, token, and cost reports;
- Guest/Admin local boundary, CSRF/rate limit/task limit, HTML/Markdown
  sanitization, prompt-injection/adversarial suite, and log-redaction checks;
- JSON Trace with Git/config identities and durable history.

### M23 Product Operations and Final Delivery

- document list, ingestion pipeline/status, safe development reprocess/reindex,
  and failure-history UI;
- final architecture and sequence diagrams, README, setup, troubleshooting,
  five-minute demo script/video plan, verified project highlights, technical design Q&A,
  and honest capability/non-claim ledger;
- complete FR/AC/NFR/Stage/Matrix audit with authoritative evidence;
- final clean-build and restart-from-empty Compose acceptance.

## Sequencing rule

Do not begin a milestone by weakening an earlier frozen identity or by replacing
an unimplemented capability with a label. Each milestone must add explicit
tests, failure paths, a human-readable acceptance record, STATUS updates, and an
ADR for a meaningful architecture decision.
