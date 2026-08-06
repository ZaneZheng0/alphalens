# AlphaLens final acceptance matrix

This matrix maps every named PRD Functional Requirement, Acceptance Criterion,
non-functional area, and completion stage to authoritative evidence. “Accepted”
means the cited code, tests, immutable artifacts, runtime probes, and relevant
browser path passed on the same submitted release. Labels are updated only after
the final Validators run.

## Status legend

- **Accepted** — complete within the documented boundary.
- **Bounded accepted** — complete for the frozen corpus/provider/deployment
  boundary; limitations are explicit.
- **Pending final gate** — implementation exists but final runtime evidence is
  not yet complete.
- **Rejected/disabled** — evaluated or represented, but intentionally not in the
  accepted path.
- **Out of scope** — not required by the selected A/B/D project boundary.

## Functional Requirements

| ID | Requirement | Final evidence | Current status |
|---|---|---|---|
| FR-001 | Natural-language research input | Research Workbench tests; M14/M18 browser Task | Accepted |
| FR-002 | Structured company/time/event/document/benchmark/window filters | QueryBundle schema, M18 API/UI tests, completed Task audit | Accepted |
| FR-003 | Example questions | Research, correction, multimodal UI tests | Accepted |
| FR-010 | Route classification | router tests, M12/M13/M14 reports and Trace | Accepted |
| FR-011 | Entity and time recognition | normalized QueryBundle; broader 11-company final Cases | Pending final gate (M22) |
| FR-020 | Metadata filter | Elasticsearch query contracts, temporal hard-scope tests | Accepted |
| FR-021 | BM25 and Dense | M10 report, M21 final index, M22 final retrieval | Pending final gate (M21/M22) |
| FR-022 | RRF fusion | application RRF tests, contribution Trace, M10/M22 ablation | Accepted; final regression pending M22 |
| FR-023 | Reranker | M11 frozen candidate report and M22 comparator | Rejected/disabled; no candidate passed |
| FR-024 | Parent-Child expansion | M4 builder tests, ContextPack tests, M22 context ablation | Accepted; final ablation pending M22 |
| FR-030 | Event timeline | M7/M13 relationships, M19 correction timeline | Accepted |
| FR-031 | Version status | temporal/correction schemas and 12-Case M19 report | Accepted |
| FR-032 | Correction relation | TransUnion original/amendment/supplement artifacts | Bounded accepted |
| FR-033 | Conflict disclosure | no-silent-merge tests and correction UI | Accepted |
| FR-040 | Typed Agent tools | M14/M18 tool registry and completed Tasks | Accepted |
| FR-041 | Agent step/time bounds | execution policy tests and Trace | Accepted |
| FR-042 | Agent execution timeline | durable Events, frontend reducer/tests, browser Task | Accepted |
| FR-043 | Cancel and retry | M17/M18 API/Worker/browser recovery acceptance | Accepted |
| FR-044 | SQL safety | read-only role, allowlisted template, timeout/row-cap probes | Accepted |
| FR-050 | Event window | 5/10/20 and bounded custom 1–20 session tests | Accepted |
| FR-051 | Market chart | server series API and ECharts browser acceptance | Accepted |
| FR-052 | Calculation disclosure | Calculation Evidence, formula, dates, adjustment, missing policy | Accepted |
| FR-060 | Selective multimodal trigger | M20 route policy and zero/one-call Cases | Bounded accepted |
| FR-061 | Table Evidence | immutable Artifact/table/Cell tests and UI | Bounded accepted |
| FR-062 | Chart Evidence card | M20 chart Artifact, title/series/result/source UI | Bounded accepted |
| FR-063 | Region highlight | PDF.js text/correction/chart/table BBox tests | Accepted |
| FR-064 | Multimodal fallback | visual-failure Case, no unverified numeric output | Accepted |
| FR-070 | Structured answer | ResearchAnswer schema and M15 validator report | Bounded accepted with deterministic provider |
| FR-071 | Claim-Level Citation | Citation resolver and Answer/Citation tests | Accepted |
| FR-072 | PDF original location | M16 PDF.js deep-link/page/BBox browser acceptance | Accepted |
| FR-073 | Old/new comparison | M19 synchronized dual PDF and redline | Bounded accepted |
| FR-074 | Abstention | prediction, clarification, no-document, conflict, visual failure; M22 adversarial aggregate | Pending final gate (M22) |
| FR-080 | Query Debug | normalized query/entity/time/route ledger | Accepted |
| FR-081 | Retrieval Debug | BM25/Dense/RRF/reranker/filter/chunk/timing surfaces | Accepted |
| FR-082 | Strategy comparison | M22 interactive retrieval/context/reranker ablation | Pending final gate (M22) |
| FR-083 | Trace view | durable Trace, token/cost ledger, redacted errors | Pending final gate (M22 aggregate) |
| FR-090 | Eval version identity | Unified parser/chunk/corpus/model/index/run fingerprints | Pending final gate (M22) |
| FR-091 | Eval metrics | split/category quality, latency, recovery, token/cost/security | Pending final gate (M22) |
| FR-092 | Bad Case workflow | protected API/UI and PostgreSQL note round-trip | Pending final gate (M22) |
| FR-100 | Document list | protected 123-document searchable inventory | Pending final gate (M23) |
| FR-101 | Ingestion status | artifact-derived uploaded→indexed/failed projection | Pending final gate (M23) |
| FR-102 | Reparse/index operations | typed verify/reparse/rechunk/reembed/reindex, blocked delete, history | Pending final gate (M23) |

## Acceptance Criteria

| ID | Acceptance | Authoritative proof | Current status |
|---|---|---|---|
| AC-01 | Basic retrieval finds document/page/text and exposes Debug | M10/M12/M13 reports; M21/M22 scaled regression | Pending scaled final gate |
| AC-02 | Temporal correction uses effective field and preserves unchanged content | M19 12/12 report, source hashes, dual PDF browser evidence | Bounded accepted |
| AC-03 | Agent searches, resolves date, queries market, calculates and exposes tools | M18 completed Task and validator | Accepted |
| AC-04 | Multimodal locates page/region and returns validated value or failure | M20 12/12 report and browser paths | Bounded accepted |
| AC-05 | Material claims have correct PDF/calculation Citations and highlights | M15/M16 tests, completed Task browser evidence | Accepted |
| AC-06 | Unsupported prediction/incomplete/conflict Cases abstain without invented return | M22 Unified adversarial/abstention Cases | Pending final gate |
| AC-07 | Streaming, cancel, Trace ID, non-blocking chart/PDF, user/debug isolation | M17/M18 recovery plus M22 protected/browser acceptance | Pending final gate |

## Non-functional Requirements

| Area | Required proof | Current status |
|---|---|---|
| Performance | real local samples for create/route/retrieval/market/text/Citation/visual with P50/P95, machine and method identity; no SLA claim | Pending M22 report |
| Reliability | ingestion and operation idempotency, bounded tool timeout/steps, cancellation, lease recovery, API restart, SSE resume, immutable version identities, deterministic calculation | Core accepted; final probes pending M22/M23 |
| Security | sanitized/non-executable model text, untrusted-document handling, path/Citation checks, read-only SQL, tool allowlist, redaction, Guest/Admin, CSRF, request/rate/task limits | Pending M22 final security report |
| Maintainability | Pydantic/OpenAPI, generated TypeScript, provider adapters, versioned configs/prompts, reproducible Eval, README/ADR/docs | Pending M23 final Validator |
| Browser | desktop and 390px, no page-level overflow, no console errors; Chrome/Edge-compatible standards | Pending final browser acceptance |

## Product stages and milestones

| Stage | Scope | Evidence | Status |
|---|---|---|---|
| M0 | pnpm+uv monorepo, React/Vite, FastAPI, Worker, Compose, CI | bootstrap checks | Accepted |
| M1 | deterministic vertical slice | M1 tests/status | Accepted |
| M2–M6 | immutable source, DocumentIR, Parent-Child, embedding/index gate, Gold Eval | validators and ADR-0003–0007 | Accepted |
| M7–M13 | temporal corpus, selected Qwen, hybrid/RRF/reranker audit, online retrieval, As-Of | frozen reports/validators | Accepted |
| M14–M16 | single Agent, structured answer/validators, PDF Citation | runtime tests and browser acceptance | Accepted |
| M17–M18 | durable Worker/Jobs/SSE, controls, SQL market tool/chart | Compose recovery validators | Accepted |
| M19 | correction-aware Temporal RAG | M19 report and browser evidence | Bounded accepted |
| M20 | selective multimodal Evidence | M20 report and browser evidence | Bounded accepted |
| M21 | final 123-document corpus, market, 200 Cases, Qwen final index | `validate_m21_final_foundation.py` | Pending final gate |
| M22 | unified quality, ablation, Bad Case, performance/recovery/security | `validate_m22_unified_acceptance.py` | Pending final gate |
| M23 | operations, delivery docs, empty-volume/runtime/browser/final audit | `validate_m23_final_delivery.py` and final audit | Pending final gate |

## Selected A/B/D growth paths

| Path | Requirement | Evidence | Status |
|---|---|---|---|
| A | correction-aware Temporal/Version RAG | M19 source chain, resolver, Eval, dual PDF | Bounded accepted |
| B | bounded Agentic RAG | M14–M18 tools, durable Jobs, market calculation, validation | Accepted |
| D | selective multimodal Evidence | M20 route, Artifact/Cell validation, fallback | Bounded accepted |

## Explicitly rejected or disabled alternatives

| Alternative | Decision evidence | Status |
|---|---|---|
| GraphRAG | core problem is typed temporal/version relation; no measured graph bottleneck | Out of scope |
| Multi-Agent orchestration | one bounded state machine covers required tools with lower recovery/eval complexity | Out of scope |
| Cross-Encoder in product path | both candidates failed frozen non-regression gate | Rejected |
| Real Answer LLM | no final quality/cost gate | Disabled |
| Real VLM | no final quality/cost gate | Disabled |
| Arbitrary SQL/Python/shell/browser/network tools | violates product security boundary | Not implemented |
| Source deletion from Admin UI | frozen corpus preservation | Blocked by design |
| Kubernetes/microservices | no scale evidence requiring them | Out of scope |

## Final command evidence

The project is not complete until all commands below pass after the final
artifacts are present:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_unified_acceptance.py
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

Additional authoritative evidence required outside this table:

- isolated empty-volume Compose migration/start/restart/recovery run;
- desktop and 390px browser acceptance with zero console errors;
- OpenAPI and generated TypeScript double-generation byte stability;
- final Git status and unsupported-claim audit;
- committed M21/M22/M23 Eval records and `docs/STATUS.md` snapshot.

