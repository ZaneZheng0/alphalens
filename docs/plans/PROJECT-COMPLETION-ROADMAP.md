# AlphaLens Project Completion Roadmap

- Status: Completed within the frozen public-data/local-prototype boundary
- Final audited date: 2026-08-08
- Current completed milestone: M23 Product Operations and Final Delivery
- Product source of truth: `docs/product/AlphaLens-PRD.md`
- Final acceptance matrix: `docs/delivery/FINAL-ACCEPTANCE-MATRIX.md`
- Final acceptance record: `docs/eval/M23-final-delivery.md`

## Completion definition and result

The roadmap defined completion as current repository and runtime evidence for:

1. all 42 named Functional Requirements, with FR-023 discharged by an explicit
   evaluated rejection rather than an unverified reranker;
2. AC-01 through AC-07;
3. selected growth paths A/B/D;
4. Stage 0 through Stage 6 deliverables;
5. the PRD final data range;
6. requirement-level evidence, failure paths, documentation, and quality gates.

That scope is now complete and auditable. “Complete” means complete for the
frozen local prototype boundary; it does not mean production approval, every
aspirational performance target, enterprise IAM, real Answer LLM/VLM quality, or
an investment-advice system.

## Final immutable scope

| Dimension | Accepted value |
|---|---:|
| Companies | 11 |
| Industries | 3 |
| Immutable documents | 123 |
| Event/correction chains | 31 |
| Parent units | 21,160 |
| Child units | 58,269 |
| Frozen market calculations | 35 |
| Gold Cases | 200 |
| Smoke IDs | 20 |
| Sealed holdback IDs | 20 |
| Eligible final retrieval Cases | 15 |

The Dataset is isolated by company and event chain across development, held-out,
final-test, and adversarial splits. Final-test IDs never entered Smoke, ablation,
threshold, model, prompt, or retrieval-policy selection.

## Final evidence chain

| Gate | Result | Identity |
|---|---|---|
| M21 Foundation | `M21_FINAL_FOUNDATION_VALID` | Corpus `e435e075…ea5f`; Dataset `61c392d7…a16` |
| M22 Retrieval | `M22_FINAL_RETRIEVAL_VALID` | execution Git `d5f423e5…ab6a`; Final Run `80c3e59f…34ea` |
| M22 Unified | `M22_UNIFIED_ACCEPTANCE_VALID` | execution Git `afa366ef…c0e5`; Unified Run `2d6a1769…55ca` |
| M23 Operations | `M23_DOCUMENT_OPERATIONS_ACCEPTED` | fingerprint `8d68b31a…a02` |
| M23 Empty Compose | `M23_EMPTY_COMPOSE_ACCEPTED` | SHA `2dc26b8e…2915` |
| M23 Browser | `M23_BROWSER_ACCEPTED` | SHA `beb5bcfe…bd1`; 14 observations |
| M23 Final | `M23_FINAL_DELIVERY_VALID` | execution Git `4466c66a…715` |

The different Git identities are intentional and documented by ADR-0027 and
ADR-0028. Accepted reports retain the revision that actually executed them.

## Functional and acceptance closure

The authoritative row-by-row mapping lives in
`docs/delivery/FINAL-ACCEPTANCE-MATRIX.md`.

Summary:

- 41 Functional Requirements are Accepted or Bounded accepted;
- FR-023 Cross-Encoder Reranker is Rejected/disabled because neither frozen
  candidate passed the non-regression gate;
- all seven Acceptance Criteria are Accepted or Bounded accepted;
- no named FR or AC remains Pending;
- known failures remain visible instead of being rewritten as perfect results.

## Stage 0-6 closure

| PRD stage | Delivered evidence | Status |
|---|---|---|
| Stage 0 — vertical slice | end-to-end Task, answer, Citation, PDF, Trace | Accepted |
| Stage 1 — retrieval enhancement | DocumentIR, Parent-Child, BM25, Dense, RRF, Debug, Gold Dataset; reranker gate rejected candidates | Accepted with reranker disabled |
| Stage 2 — temporal/version | relations, events, As-Of, correction, timeline, Temporal Eval | Bounded accepted |
| Stage 3 — Agent/market | one bounded state machine, four Typed Tools, SQL market, calculation, durable SSE | Accepted |
| Stage 4 — generation/validation | ContextPack, ResearchAnswer, Citation/Numeric/Temporal validation | Bounded accepted with deterministic Answer Provider |
| Stage 5 — multimodal | table/chart Artifacts, selective route, Cell validation, fallback | Bounded accepted with deterministic visual adapter |
| Stage 6 — product completion | Eval, Bad Case, ablations, performance/security/recovery, operations, docs, browser and Compose evidence | Accepted within local boundary |

## Milestone closure

| Milestones | Outcome |
|---|---|
| M0–M6 | monorepo/bootstrap, immutable sources, parser, chunks, model/index gates, initial Eval |
| M7–M13 | temporal corpus, selected Qwen, hybrid retrieval, reranker audit, online retrieval, As-Of |
| M14–M16 | bounded Agent, structured answer and validators, PDF.js Citation |
| M17–M18 | durable Worker/Jobs/SSE, controls, read-only market SQL, ECharts |
| M19 | correction-aware Temporal RAG and synchronized old/new Evidence |
| M20 | selective multimodal Evidence and fail-safe fallback |
| M21 | final 123-document corpus, 200 Cases, market snapshots, final Qwen index |
| M22 | frozen Retrieval, Unified Eval, seven ablations, Bad Case, performance/recovery/security |
| M23 | typed document operations, empty-volume restart, final browser and delivery audit |

## Selected A/B/D growth paths

- **A — Correction-aware Temporal/Version RAG:** accepted for the reviewed
  TransUnion correction chain and final typed event relations; no blanket
  arbitrary-document correction claim.
- **B — Bounded Agentic RAG:** accepted with one explicit state machine, four
  Typed Tools, durable at-least-once Jobs, idempotency, cancellation, retry, and
  recovery; no multi-Agent or arbitrary tool execution.
- **D — Selective multimodal Evidence:** accepted for text-first one-page routing,
  immutable chart/table Artifacts, exact Cell validation, and explicit fallback;
  no real VLM quality claim.

## P0/P1/P2 boundary

- P0 product flows are implemented and verified, except that the P0 Reranker
  item is intentionally disabled after both candidates failed the frozen gate.
- Selected P1 additions are present: old/new PDF comparison, chart region
  highlighting, strategy comparator, Eval Dashboard, Bad Case notes, and Task
  history.
- Selected P2 additions are present where they strengthen the demo boundary:
  bounded custom event windows and a local document-operations console.
- Markdown export, Semantic Claim Model validation, cross-model fallback,
  OpenTelemetry, Redis Streams, local Answer Model fallback, full IAM, sharing,
  and broad user-note workflows were not selected and are not claimed.

## Quality results and retained Bad Cases

- Retrieval Acceptance RRF Recall@10: `0.951389` over 144 non-final Cases;
- one-time Final overall RRF Recall@10: `0.952830`;
- eligible final-test RRF Recall@10: `0.966667`;
- zero RRF Zero-Hit Cases and zero Hard-Negative outranks;
- Unified Eval: `190 / 200` PASS and 10 retained Bad Cases;
- known final temporal Case `final_temporal_version_final_test_001` remains at
  Recall@10 `0.5`.

## NFR result and known gaps

- Reliability evidence passed for idempotency, bounded steps/timeouts,
  cancellation, lease recovery, API restart, SSE resume, immutable identity,
  and deterministic calculations.
- Security evidence passed all 14 fixed local Cases, while enterprise IAM,
  distributed rate limiting, arbitrary tools, and production certification
  remain out of scope.
- OpenAPI and generated TypeScript were byte-stable across two generations.
- Fourteen browser observations passed at desktop and 390px with zero overflow,
  zero console errors, and API connectivity; this is not a full Chrome/Edge
  version matrix.
- Local Hybrid Retrieval P95 is `4255.665 ms`, above the initial PRD target of
  `800 ms`. The result is measured and disclosed; no production SLA is claimed.

## Final repository gate snapshot

- frontend: 22 test files / 79 tests, lint, typecheck and production build PASS;
- Python: 407 tests, Ruff and Pyright PASS;
- contract: OpenAPI and generated TypeScript byte-stable;
- deployment: `docker compose config --quiet` PASS;
- evidence: M21, M22 Retrieval, M22 Unified and M23 Validators PASS.

The remaining Vite large-chunk warning and third-party Starlette deprecation
warning are documented maintenance observations, not failed gates.

## Permanent non-claims

```text
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

The sealed Final Holdback must not be rerun. Future work must start from new
versioned configs/datasets and a new acceptance protocol rather than modifying
or relabeling the accepted evidence chain.
