# AlphaLens final acceptance matrix

- Audited on: 2026-08-08
- Product source: `docs/product/AlphaLens-PRD.md`
- Final record: `docs/eval/M23-final-delivery.md`
- Status: Complete within the documented public-data/local-prototype boundary

This matrix maps every named PRD Functional Requirement, Acceptance Criterion,
non-functional area, execution stage, and selected A/B/D growth path to current
authoritative evidence. Evidence spans multiple intentional execution commits;
ADR-0027 and ADR-0028 prohibit relabeling an accepted report with a later Git
SHA or reopening the sealed Final Holdback.

## Status legend

- **Accepted** — complete within the documented requirement boundary.
- **Bounded accepted** — complete for the frozen corpus/provider/deployment
  slice; the narrower boundary is explicit.
- **Rejected/disabled** — evaluated but intentionally absent from the accepted
  product path.
- **Measured with known gap** — required evidence exists, but an aspirational
  target was not met and is not reported as a pass.
- **Out of scope** — not required by the selected A/B/D project boundary.

## Final execution identities

| Evidence stage | Execution Git / fingerprint |
|---|---|
| Retrieval Acceptance and one-time Final | Git `d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`; Final Run `80c3e59fd2c727c2643d193bf6590196aa1ecf7fb8da83a42d661746a1a234ea` |
| Unified Eval, Performance, Security | Git `afa366ef224c2e85e77c05eecac74c84ac41c0e5`; Unified Run `2d6a176920b3fdd5461fb4fa1cc4eab4565c178cfb05146d3c134f849e0f55ca` |
| Operations, Empty Compose, Browser | Git `4466c66af6132ebb084ab3e23a336a2b34685715`; Operations fingerprint `8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02` |

## Functional Requirements

| ID | Requirement | Final evidence | Final status |
|---|---|---|---|
| FR-001 | Natural-language research input | Research Workbench tests; accepted `/research` and durable Task browser routes | Accepted |
| FR-002 | Structured company/time/event/document/benchmark/window filters | QueryBundle schema, API/UI tests, completed Task audit | Accepted |
| FR-003 | Example questions | research, correction, multimodal and refusal UI tests | Accepted |
| FR-010 | Route classification | router tests, M12–M14 reports, durable Trace | Accepted |
| FR-011 | Entity and time recognition | normalized QueryBundle, alias/report-period handling, 11-company Unified Cases | Accepted |
| FR-020 | Metadata filter | bounded Elasticsearch query contracts and pre-retrieval As-Of/document hard scope | Accepted |
| FR-021 | BM25 and Dense | final 58,269-Child Qwen index; independent real BM25/Dense lanes in M22 reports | Accepted |
| FR-022 | RRF fusion | application contribution Trace, metadata-profiled fusion, final RRF regression | Accepted |
| FR-023 | Reranker | frozen BGE/Qwen Cross-Encoder report and M22 comparator | Rejected/disabled; neither candidate passed non-regression gate |
| FR-024 | Parent-Child expansion | structural builder tests, ContextPack tests, M22 context ablation | Accepted |
| FR-030 | Event timeline | M7/M13 typed relationships, M19 correction timeline | Accepted |
| FR-031 | Version status | temporal/correction schemas and 12-Case M19 report | Accepted |
| FR-032 | Correction relation | reviewed TransUnion original/amendment/supplement chain | Bounded accepted |
| FR-033 | Conflict disclosure | no-silent-merge tests, refusal Evidence, correction UI | Accepted |
| FR-040 | Typed Agent tools | four-tool registry, M14/M18 completed durable Tasks | Accepted |
| FR-041 | Agent step/time bounds | four-call policy, timeout and bounded-rewrite tests | Accepted |
| FR-042 | Agent execution timeline | durable Events/Tool Calls, frontend idempotent reducer and Task browser evidence | Accepted |
| FR-043 | Cancel and retry | queued/running cancellation, rerun, failed-step retry, lease recovery | Accepted |
| FR-044 | SQL safety | allowlisted parameterized template, read-only role, timeout/row-cap/audit probes | Bounded accepted for local PostgreSQL deployment |
| FR-050 | Event window | 5/10/20 and bounded custom 1–20 trading-session tests | Accepted |
| FR-051 | Market chart | server-authoritative series API and ECharts browser acceptance | Accepted |
| FR-052 | Calculation disclosure | Calculation Evidence, formula, dates, adjustment and missing-session policy | Accepted |
| FR-060 | Selective multimodal trigger | M20 zero/one-call text-first routing Cases | Bounded accepted |
| FR-061 | Table Evidence | immutable Artifact/table/Cell contracts, tests and UI | Bounded accepted |
| FR-062 | Chart Evidence card | accepted Apple chart Artifact, title/series/result/source UI | Bounded accepted |
| FR-063 | Region highlight | PDF.js text/correction/chart/table normalized BBox tests | Accepted |
| FR-064 | Multimodal fallback | visual-failure Case with no unverified numeric output | Accepted |
| FR-070 | Structured answer | ResearchAnswer schema and M15 validation report | Bounded accepted with deterministic Answer Provider |
| FR-071 | Claim-Level Citation | allowlisted Evidence IDs, server resolver, answer/Citation tests | Accepted |
| FR-072 | PDF original location | PDF.js deep link, page, Quote and BBox browser paths | Accepted |
| FR-073 | Old/new comparison | synchronized dual PDF, independent highlights and field redline | Bounded accepted |
| FR-074 | Abstention | 41 Unified abstention Cases, prediction/no-document/conflict/visual failure paths | Accepted |
| FR-080 | Query Debug | normalized entity/time/filter/route ledger | Accepted |
| FR-081 | Retrieval Debug | BM25/Dense/RRF/reranker/filter/chunk/timing surfaces | Accepted |
| FR-082 | Strategy comparison | seven ablations and protected interactive comparator | Accepted |
| FR-083 | Trace view | durable route/retrieval/tool/answer/validation history plus local token/cost ledger | Accepted |
| FR-090 | Eval version identity | parser/chunk/corpus/model/index/config/run/report fingerprints | Accepted |
| FR-091 | Eval metrics | split/category quality, latency, recovery, token/cost and security reports | Bounded accepted; local/deterministic boundaries disclosed |
| FR-092 | Bad Case workflow | expected/actual Evidence, protected API/UI, PostgreSQL note row-version round-trip | Bounded accepted |
| FR-100 | Document list | protected searchable 123-document Manifest-derived inventory | Accepted |
| FR-101 | Ingestion status | Source→Viewer→IR→Chunk→Vector→Index artifact-derived projection | Accepted |
| FR-102 | Reparse/index operations | typed verify/reparse/rechunk/reembed/reindex, blocked delete, fixed CLI and history | Bounded accepted for local developer operations |

No Functional Requirement remains in a Pending state. FR-023 is an explicit
negative engineering result, not an unexecuted item.

## Acceptance Criteria

| ID | Acceptance | Authoritative proof | Final status |
|---|---|---|---|
| AC-01 | Basic retrieval finds document/page/text and exposes Debug | M21 index; 144-Case Acceptance; one-time 159-Case Final; PDF/Debug browser paths | Accepted |
| AC-02 | Temporal correction uses effective field and preserves unchanged content | M19 12/12 report, immutable sources, dual PDF browser evidence | Bounded accepted |
| AC-03 | Agent searches, resolves date, queries market, calculates and exposes tools | M18 completed durable Task, read-only SQL probes and validator | Accepted |
| AC-04 | Multimodal locates page/region and returns validated value or failure | M20 12/12 report, exact Cell mapping and browser paths | Bounded accepted |
| AC-05 | Material claims have correct PDF/calculation Citations and highlights | M15/M16 tests, server resolver and completed Task browser evidence | Accepted |
| AC-06 | Unsupported prediction/incomplete/conflict Cases abstain without invented return | Unified abstention/status policies `1.0`; no-inference refusal paths | Accepted |
| AC-07 | Streaming, cancel, Trace ID, non-blocking chart/PDF, user/debug isolation | M17/M18 recovery, protected routes and 14-observation final browser report | Accepted within local browser/deployment boundary |

## Non-functional Requirements

| Area | Final evidence | Final status |
|---|---|---|
| Performance | seven operations × five post-warmup samples; request creation P95 `48.911 ms`, route `52.646 ms`, market calculation `4.622 ms`, text task `2886.315 ms`, Citation `189.413 ms`, visual `157.904 ms`, Hybrid Retrieval `4255.665 ms` | Measured with known gap: Hybrid Retrieval exceeds initial `800 ms` target; no SLA claim |
| Reliability | ingestion/operation idempotency, bounded steps/timeouts, cancellation, dual-Worker lease exclusion, stale-lease recovery, API restart, SSE resume, atomic Alias, immutable identities, deterministic calculation | Accepted for local single-node Compose |
| Security | 14/14 fixed Cases; sanitized non-executable frontend content, untrusted-document handling, path/Citation checks, read-only SQL, tool allowlist, redaction, Guest/Admin, CSRF, request/rate/task limits | Bounded accepted; not enterprise IAM or production certification |
| Maintainability | Pydantic/OpenAPI, generated TypeScript, provider adapters, versioned configs/prompts, reproducible Eval, README/ADR/delivery docs | Accepted |
| Browser | seven final routes at `1280 × 900` and `390 × 844`; zero page overflow, zero console errors, API connected | Bounded accepted; one local Chromium-compatible runtime, not every recent Chrome/Edge version |

## PRD Stage 0-6

| Stage | Required scope | Final evidence | Status |
|---|---|---|---|
| Stage 0 | end-to-end vertical slice | real Task, answer contract, Citation PDF route and Trace | Accepted |
| Stage 1 | DocumentIR, structural chunks, Parent-Child, BM25/Dense/RRF/Reranker audit, Debug, Gold Dataset | M3–M11 validators, final index and M22 ablations | Accepted with reranker disabled after failed gate |
| Stage 2 | relation/event/As-Of/correction/timeline/Temporal Eval | M12/M13/M19 reports and browser route | Bounded accepted |
| Stage 3 | Router, state machine, four tools, market snapshot/calculation, SSE/Agent timeline/Eval | M14/M17/M18 durable Tasks and recovery probes | Accepted |
| Stage 4 | Context Compiler, ResearchAnswer and validators | M12/M15/M16 reports and completed Task | Bounded accepted with deterministic provider |
| Stage 5 | table/chart Artifacts, visual Evidence, card and Eval | M20 report and browser route | Bounded accepted with deterministic visual adapter |
| Stage 6 | Eval Dashboard, Bad Case, performance/cost, CI/CD, README, demo, project highlights and technical design material | M22/M23 reports; 79 frontend and 407 Python tests; delivery files and full repository gates | Accepted within local prototype boundary |

## M0-M23 product milestones

| Milestone range | Scope | Status |
|---|---|---|
| M0–M6 | bootstrap, immutable data, parser, chunks, model/index gates, initial Eval | Accepted |
| M7–M13 | temporal corpus, Qwen selection, hybrid/RRF/reranker audit, online retrieval, As-Of | Accepted within frozen corpus |
| M14–M16 | bounded Agent, structured answer/validators, PDF Citation | Accepted/bounded accepted |
| M17–M18 | durable Worker/Jobs/SSE, controls, read-only SQL market tool/chart | Accepted |
| M19 | correction-aware Temporal RAG | Bounded accepted |
| M20 | selective multimodal Evidence | Bounded accepted |
| M21 | final corpus/market/Dataset/Qwen index | Accepted |
| M22 | frozen Retrieval, Unified Eval, ablation, Bad Case, performance/recovery/security | Accepted local release gate; latency gap disclosed |
| M23 | document operations, empty-volume restart, browser and final delivery | Accepted local final-delivery gate |

## Selected A/B/D growth paths

| Path | Requirement | Evidence | Status |
|---|---|---|---|
| A | correction-aware Temporal/Version RAG | M19 source chain, resolver, Eval and dual PDF | Bounded accepted |
| B | bounded Agentic RAG | M14–M18 typed tools, durable Jobs, market calculation and validation | Accepted |
| D | selective multimodal Evidence | M20 route, Artifact/Cell validation and fallback | Bounded accepted |

## Priority boundary

| Priority | Result |
|---|---|
| P0 | implemented and verified, except Reranker is explicitly evaluated/rejected rather than enabled |
| Selected P1 | dual PDF, chart highlight, strategy comparator, Eval Dashboard, Bad Case and Task history delivered |
| Selected P2 | bounded custom event windows and local document operations delivered |
| Unselected P1/P2 | Markdown export, semantic model validator, cross-model fallback, OpenTelemetry, Redis Streams, local model fallback, full IAM, sharing and broad research notes are not claimed |

## Explicitly rejected or disabled alternatives

| Alternative | Decision evidence | Status |
|---|---|---|
| GraphRAG | core problem is typed temporal/version relation; no measured graph bottleneck | Out of scope |
| Multi-Agent orchestration | one bounded state machine covers required tools with lower recovery/eval complexity | Out of scope |
| Cross-Encoder in product path | both candidates failed frozen non-regression gate | Rejected/disabled |
| Real Answer LLM | no final quality/cost gate | Disabled |
| Real VLM | no final quality/cost gate | Disabled |
| Arbitrary SQL/Python/shell/browser/network/path tools | violates the accepted security boundary | Not implemented |
| Source deletion from Admin UI | frozen corpus preservation | Blocked by design |
| Kubernetes/microservices | no measured scale requirement | Out of scope |

## Final quality facts

- Retrieval Acceptance: 144 Cases, RRF Recall@10 `0.951389` overall and
  `0.982759` held-out;
- one-time Final: 159 Evidence-bearing Cases, RRF Recall@10 `0.952830` overall
  and `0.966667` across 15 eligible final-test Cases;
- RRF Zero-Hit Cases: `0`; Hard-Negative outrank rate: `0`;
- Unified: `190 / 200` PASS, 10 retained Bad Cases, full-recall retrieval Case
  rate and Citation alignment `0.937107`;
- known final temporal Case `final_temporal_version_final_test_001` remains at
  Recall@10 `0.5`;
- seven recovery probes and all 14 security Cases passed;
- external billed model cost: `$0.00`;
- `production_approved=false` and `production_sla_claimed=false`.

## Final command evidence

The sealed Final Holdback command is historical and must not be rerun. The
accepted artifacts are validated read-only with:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_final_retrieval.py
uv run python scripts/build_m22_unified_eval.py
uv run python scripts/run_m22_performance_acceptance.py
uv run python scripts/run_m22_security_acceptance.py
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

Completion also requires the three M23 JSON reports and this delivery set to be
committed, a clean Git worktree, and an unsupported-claim audit. The repository
history is authoritative for the later evidence-publication commit; accepted
reports preserve their original execution Git identities.
